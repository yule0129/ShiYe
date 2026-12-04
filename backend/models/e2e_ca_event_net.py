"""
E2E-CAEventNet: End-to-End Multi-Scale Feature Pyramid + Differentiable Log-Domain
Sinkhorn Optimal Transport + Bidirectional Cross-View Transformer for Multi-View
Social Event Clustering & Metric Learning.

Takes raw RGB image tensors (B, 3, 224, 224) end-to-end and supports two-stage
differential-LR fine-tuning (Stage 1: Head Warmup, Stage 2: Unfrozen FPN Backbone).
"""

from __future__ import annotations

import copy
import math
from typing import Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision.models as tv_models


class GeMPool2d(nn.Module):
    """Generalized Mean Pooling (Radenović et al., TPAMI 2019) with learnable exponent p."""

    def __init__(self, p: float = 3.0, eps: float = 1e-6):
        super().__init__()
        self.p = nn.Parameter(torch.ones(1) * p)
        self.eps = eps

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # Clamp spatial activations positively before p-norm pooling (MPS-safe)
        p_val = self.p.clamp(min=1.0, max=6.0)
        x_pos = F.relu(x).clamp(min=self.eps)
        return x_pos.pow(p_val).mean(dim=(2, 3)).pow(1.0 / p_val)


class LogSinkhornOT(nn.Module):
    """Differentiable Log-Domain Sinkhorn-Knopp Optimal Transport Layer."""

    def __init__(self, eps: float = 0.07, n_iters: int = 15):
        super().__init__()
        self.eps = eps
        self.n_iters = n_iters

    def forward(self, tok_a: torch.Tensor, tok_b: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            tok_a: (B, K, D) L2-normalized local tokens
            tok_b: (B, K, D) L2-normalized local tokens
        Returns:
            plan: (B, K, K) doubly-stochastic optimal transport plan
            ot_sim: (B, 1) expected cosine similarity under optimal transport plan
        """
        sim = torch.bmm(tok_a, tok_b.transpose(1, 2))  # (B, K, K)
        cost = 1.0 - sim
        K_dim = tok_a.size(1)
        log_mu = -math.log(K_dim)
        log_nu = -math.log(K_dim)

        log_P = -cost / self.eps
        u = torch.zeros(tok_a.size(0), K_dim, device=tok_a.device)
        v = torch.zeros(tok_a.size(0), K_dim, device=tok_a.device)

        for _ in range(self.n_iters):
            u = log_mu - torch.logsumexp(log_P + v.unsqueeze(1), dim=2)
            v = log_nu - torch.logsumexp(log_P + u.unsqueeze(2), dim=1)

        plan = torch.exp(log_P + u.unsqueeze(2) + v.unsqueeze(1))
        ot_sim = (plan * sim).sum(dim=(1, 2)).unsqueeze(-1)
        return plan, ot_sim


class CrossViewTransformerBlock(nn.Module):
    """Bidirectional Multi-Head Cross-View Attention + FFN Block."""

    def __init__(self, dim: int = 128, num_heads: int = 4, dropout: float = 0.12):
        super().__init__()
        self.attn = nn.MultiheadAttention(dim, num_heads=num_heads, dropout=dropout, batch_first=True)
        self.norm1 = nn.LayerNorm(dim)
        self.norm2 = nn.LayerNorm(dim)
        self.ffn = nn.Sequential(
            nn.Linear(dim, dim * 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(dim * 2, dim),
        )

    def forward(self, q_tok: torch.Tensor, kv_tok: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        out, weights = self.attn(q_tok, kv_tok, kv_tok, need_weights=True, average_attn_weights=True)
        h = self.norm1(q_tok + out)
        h = self.norm2(h + self.ffn(h))
        return h, weights


class E2ECAEventNet(nn.Module):
    """
    End-to-End Multi-View Deep Metric Learning & Optimal Transport Network.
    """

    def __init__(self, token_dim: int = 128, emb_dim: int = 256, num_relations: int = 4, pretrained: bool = True):
        super().__init__()
        backbone = tv_models.mobilenet_v3_large(weights=tv_models.MobileNet_V3_Large_Weights.DEFAULT if pretrained else None)
        # MobileNetV3-Large features[0..12] -> 14x14 (112 ch), features[13..16] -> 7x7 (960 ch)
        self.stage_low = nn.Sequential(*list(backbone.features.children())[:13])
        self.stage_high = nn.Sequential(*list(backbone.features.children())[13:])

        # Multi-Scale FPN Token Adapter: fuse 14x14 (112ch) + 7x7 (960ch) -> 4x4 (16 tokens x 128d)
        self.lat_low = nn.Conv2d(112, token_dim, kernel_size=1)
        self.lat_high = nn.Conv2d(960, token_dim, kernel_size=1)
        self.fpn_fuse = nn.Sequential(
            nn.Conv2d(token_dim, token_dim, kernel_size=3, padding=1, groups=4),
            nn.BatchNorm2d(token_dim),
            nn.GELU(),
        )

        # Frozen 4-level semantic hierarchy anchor + learnable log-scale hierarchy weights
        self.sem_proj = nn.Sequential(*list(backbone.classifier.children())[:2])   # 960 -> 1280
        self.cls_proj = nn.Sequential(*list(backbone.classifier.children())[2:])   # 1280 -> 1000
        for p in list(self.sem_proj.parameters()) + list(self.cls_proj.parameters()):
            p.requires_grad = False
        self.hier_logits = nn.Parameter(torch.tensor([1.2, 0.2, -1.5, -1.5]))
        self.sem_pair_scale = nn.Parameter(torch.tensor(0.2))

        # Generalized Mean Pooling (TPAMI 2019) for salient regional aggregation
        self.gem_low = GeMPool2d(p=2.5)
        self.gem_high = GeMPool2d(p=3.0)

        # Global Metric Learning Embedding Head (256-d L2-normalized)
        self.global_head = nn.Sequential(
            nn.Linear(960 + token_dim, 384),
            nn.LayerNorm(384),
            nn.GELU(),
            nn.Dropout(0.15),
            nn.Linear(384, emb_dim),
        )

        # Differentiable Sinkhorn Optimal Transport
        self.sinkhorn = LogSinkhornOT(eps=0.07, n_iters=15)

        # 2-Layer Bidirectional Cross-View Transformer
        self.cv_layer1 = CrossViewTransformerBlock(dim=token_dim, num_heads=4, dropout=0.12)
        self.cv_layer2 = CrossViewTransformerBlock(dim=token_dim, num_heads=4, dropout=0.12)
        self.relation_attention = None

        # Pairwise Classifier Heads (Event Affinity + 4-Class Complementary Relation)
        # [pooled_a, pooled_b, ot_sim, global_cos, ot_entropy, center_a, center_b, center_diff, 12-d image priors]
        pair_in_dim = token_dim * 2 + 18
        self.pair_proj = nn.Sequential(
            nn.Linear(pair_in_dim, 256),
            nn.LayerNorm(256),
            nn.GELU(),
            nn.Dropout(0.15),
            nn.Linear(256, 128),
            nn.LayerNorm(128),
            nn.GELU(),
        )
        self.affinity_head = nn.Linear(128, 1)
        self.relation_head = nn.Linear(128, num_relations)
        self.rel_prior_skip = nn.Linear(12, num_relations)
        self.relation_geometry = nn.Sequential(
            nn.Linear(20, 64), nn.GELU(), nn.Linear(64, 64), nn.GELU(), nn.Linear(64, num_relations))
        nn.init.zeros_(self.relation_geometry[-1].weight)
        nn.init.zeros_(self.relation_geometry[-1].bias)

        # Disable inplace activations in torchvision MobileNetV3 blocks for Stage-2 MPS backward
        for m in self.modules():
            if hasattr(m, "inplace"):
                m.inplace = False

    def set_backbone_trainable(self, unfreeze_high: bool) -> None:
        # In Stage 2 (unfreeze_high=True), unfreeze stage_low and stage_high
        # while keeping sem_proj and cls_proj frozen as the semantic hierarchy anchor.
        for p in self.stage_low.parameters():
            p.requires_grad = unfreeze_high
        for p in self.stage_high.parameters():
            p.requires_grad = unfreeze_high
        for p in list(self.sem_proj.parameters()) + list(self.cls_proj.parameters()):
            p.requires_grad = False

    @staticmethod
    def extract_spatial_priors(img: torch.Tensor) -> torch.Tensor:
        """Extracts differentiable composition cues (center_ratio, mean_bright, std_bright, warmth)."""
        mean = img.new_tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        std = img.new_tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        rgb = (img * std + mean).clamp(0.0, 1.0)
        y = 0.299 * rgb[:, 0] + 0.587 * rgb[:, 1] + 0.114 * rgb[:, 2]
        gx = (y[:, :, 1:] - y[:, :, :-1]).abs()
        gy = (y[:, 1:, :] - y[:, :-1, :]).abs()
        grad = F.pad(gx, (0, 1, 0, 0)) + F.pad(gy, (0, 0, 0, 1))
        center_grad = grad[:, 56:168, 56:168].mean(dim=(1, 2))
        border_grad = grad.mean(dim=(1, 2)) + 1e-6
        center_ratio = center_grad / border_grad
        mean_bright = y.mean(dim=(1, 2))
        std_bright = y.std(dim=(1, 2))
        warmth = (rgb[:, 0] - rgb[:, 2]).mean(dim=(1, 2))
        return torch.stack([center_ratio, mean_bright, std_bright, warmth], dim=-1)

    def encode_hierarchy(self, img: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """
        Encodes a batch of raw RGB images (B, 3, 224, 224) into:
          - tokens: (B, 16, 128) L2-normalized local spatial tokens
          - global_emb: (B, 256) L2-normalized metric learning embedding
          - hier_emb: (B, 3352) weighted concatenation of 4-level MobileNetV3 hierarchy
        """
        f_low = self.stage_low(img)        # (B, 112, 14, 14)
        f_high = self.stage_high(f_low)    # (B, 960, 7, 7)

        p_high = self.lat_high(f_high)     # (B, 128, 7, 7)
        p_low = self.lat_low(f_low)        # (B, 128, 14, 14)
        p_fpn = p_high + F.adaptive_avg_pool2d(p_low, (7, 7))
        p_fpn = self.fpn_fuse(p_fpn)       # (B, 128, 7, 7)

        tok_grid = F.interpolate(p_fpn, size=(4, 4), mode="bilinear", align_corners=False)  # (B, 128, 4, 4)
        tokens = F.normalize(tok_grid.flatten(2).transpose(1, 2), dim=-1)  # (B, 16, 128)

        fl_pool = F.normalize(self.gem_low(f_low), dim=-1)
        fh_gem = self.gem_high(f_high)
        fh_pool = f_high.mean(dim=(2, 3))
        fh_norm = F.normalize(0.5 * F.normalize(fh_pool, dim=-1) + 0.5 * F.normalize(fh_gem, dim=-1), dim=-1)
        sem_1280 = self.sem_proj(fh_pool)
        sem_norm = F.normalize(sem_1280, dim=-1)
        cls_1000 = self.cls_proj(sem_1280)
        cls_norm = F.normalize(cls_1000, dim=-1)

        w = F.softplus(self.hier_logits)
        hier_emb = torch.cat(
            [w[0] * fl_pool, w[1] * fh_norm, w[2] * sem_norm, w[3] * cls_norm],
            dim=-1,
        )

        g_raw = torch.cat([fh_pool, p_fpn.mean(dim=(2, 3))], dim=-1)
        global_emb = F.normalize(self.global_head(g_raw), dim=-1)
        return tokens, global_emb, hier_emb

    def encode_single(self, img: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        tokens, global_emb, _ = self.encode_hierarchy(img)
        return tokens, global_emb

    @staticmethod
    def relation_cues(images):
        if images.ndim == 2:
            return images
        small = F.interpolate(images, size=(128, 128), mode='bilinear', align_corners=False)
        rgb = (small * small.new_tensor([.229, .224, .225])[None, :, None, None]
               + small.new_tensor([.485, .456, .406])[None, :, None, None]).clamp(0, 1)
        gray = (rgb * rgb.new_tensor([.299, .587, .114])[None, :, None, None]).sum(dim=1)
        g = F.pad(gray.diff(dim=2).abs(), (1, 0)) + F.pad(gray.diff(dim=1).abs(), (0, 0, 1, 0))
        mean = g.mean((1, 2))
        old = E2ECAEventNet.extract_spatial_priors(images)
        return torch.cat((old, torch.stack((g[:,32:96,32:96].mean((1, 2))/(mean+1e-6),
                                             gray.mean((1, 2)), mean, gray.std((1, 2))), -1)), -1)

    def forward_pair(
        self,
        img_a: torch.Tensor,
        img_b: torch.Tensor,
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, Tuple[torch.Tensor, torch.Tensor]]:
        return self.forward_encoded(self.encode_hierarchy(img_a), self.encode_hierarchy(img_b), img_a, img_b)

    def enable_relation_attention(self):
        if self.relation_attention is None:
            self.relation_attention = nn.ModuleList([copy.deepcopy(self.cv_layer1),copy.deepcopy(self.cv_layer2)])

    def relation_pair_features(self, tok_a, tok_b, layers):
        first,second=layers
        ha1,_=first(tok_a,tok_b)
        hb1,_=first(tok_b,tok_a)
        ha2,attention=second(ha1,hb1)
        hb2,_=second(hb1,ha1)
        inner=(5,6,9,10)
        outer=(0,1,2,3,4,7,8,11,12,13,14,15)
        def contrast(x):
            return (x[:,inner].abs().mean(dim=(1,2)) /
                    (x[:,outer].abs().mean(dim=(1,2))+1e-6)).unsqueeze(-1)
        a,b=contrast(ha2),contrast(hb2)
        return (ha2.max(1).values,hb2.max(1).values,a,b,(a-b).abs()),attention

    def forward_encoded(self, encoding_a, encoding_b, img_a, img_b):
        tok_a, emb_a, hier_a = encoding_a
        tok_b, emb_b, hier_b = encoding_b
        ot_plan, ot_sim = self.sinkhorn(tok_a, tok_b)
        global_cos = (emb_a * emb_b).sum(dim=-1, keepdim=True)
        sem_cos = (F.normalize(hier_a, dim=-1) * F.normalize(hier_b, dim=-1)).sum(dim=-1)
        ot_entropy = -(ot_plan * (ot_plan + 1e-8).log()).sum(dim=(1, 2)).unsqueeze(-1) * 0.25

        cues_a = self.relation_cues(img_a)
        cues_b = self.relation_cues(img_b)
        priors_a, priors_b = cues_a[:, :4], cues_b[:, :4]
        priors_diff = (priors_a - priors_b).abs()
        priors_cat = torch.cat([priors_a, priors_b, priors_diff], dim=-1)

        def project(values):
            return self.pair_proj(torch.cat((*values[:2],ot_sim,global_cos,ot_entropy,*values[2:],priors_cat),dim=-1))

        affinity_features, attn_map = self.relation_pair_features(tok_a,tok_b,(self.cv_layer1,self.cv_layer2))
        h=project(affinity_features)
        same_logit = self.affinity_head(h).squeeze(-1) + self.sem_pair_scale * (sem_cos - 0.32)
        if self.relation_attention is not None:
            relationship,attn_map=self.relation_pair_features(tok_a,tok_b,self.relation_attention)
            h=project(relationship)
        a, b = cues_a[:, 4:], cues_b[:, 4:]
        geom = torch.cat((a.minimum(b), a.maximum(b), (a-b).abs(),
                          cues_a[:, :4].minimum(cues_b[:, :4]), cues_a[:, :4].maximum(cues_b[:, :4])), -1)
        geom = geom * geom.new_tensor([4,8,32,10]*5)
        rel_logits = self.relation_head(h) + self.rel_prior_skip(priors_cat) + self.relation_geometry(geom)
        return same_logit, rel_logits, ot_plan, attn_map, (emb_a, emb_b)
