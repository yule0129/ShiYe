"""Small, independent V4 content router and whole-page ranking critic.

Scores express learned relative preference, not a certified design percentage.
The production M1 renderer and all sealed recognition weights are read-only.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn
from torchvision.models import mobilenet_v3_small

ROOT = Path(__file__).resolve().parents[2]
THEMES = ('dark_chalkboard', 'bw_editorial', 'warm_paper',
          'blur_cinema', 'sunny_calendar', 'sky_bleed')
FEATURE_NAMES = ('brightness', 'brightness_spread', 'warmth', 'saturation',
                 'portrait_fraction', 'landscape_fraction', 'aspect_mean',
                 'face_area', 'face_count', 'upper_brightness', 'upper_smoothness',
                 'sky_fraction', 'photo_count', 'contrast', 'colour_variation',
                 'aspect_variation')
VISUAL_SIZE = (192, 256)
PRETRAINED = Path.home()/'.cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth'


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def page_tensor(path):
    """Preserve the entire page, including outer typography, without centre cropping."""
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        array = np.asarray(image.resize(VISUAL_SIZE, Image.Resampling.LANCZOS)).copy()
    tensor = torch.from_numpy(array).permute(2, 0, 1).float()/255
    mean = torch.tensor([.485, .456, .406])[:, None, None]
    std = torch.tensor([.229, .224, .225])[:, None, None]
    return (tensor-mean)/std


class ContentAwareV4Router(nn.Module):
    """Image-derived semantics -> learned theme logits -> diverse sampling.

    The M2 trainer distils rankings of *training albums only* into this small
    policy. No reference test score or holdout layout is available during fit.
    Untrained use is deliberately rejected rather than labelled AI inference.
    """
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(len(FEATURE_NAMES), 32), nn.SiLU(),
                                 nn.Linear(32, len(THEMES)))
        self.register_buffer('feature_mean', torch.zeros(len(FEATURE_NAMES)))
        self.register_buffer('feature_std', torch.ones(len(FEATURE_NAMES)))
        self.register_buffer('fitted', torch.tensor(False))
        self.memory = {}
        self._detector = None
        self._analysis = {}

    def forward(self, features):
        return self.net((features-self.feature_mean)/self.feature_std.clamp_min(.01))

    def analyze(self, paths):
        """Actual pixels and actual YuNet boxes; no synthetic content vectors."""
        if self._detector is None:
            self._detector = cv2.FaceDetectorYN.create(
                str(ROOT/'checkpoints/face_detection_yunet_2023mar.onnx'),
                '', (320, 320), .8, .3)
        rows = []
        photos = []
        for path in paths:
            key = str(path)
            if key not in self._analysis:
                image = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
                image.thumbnail((1000, 1000))
                rgb = np.asarray(image)
                h, w = rgb.shape[:2]
                self._detector.setInputSize((w, h))
                _, detections = self._detector.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
                faces = []
                for box in ([] if detections is None else detections):
                    x, y, fw, fh = box[:4]
                    a, b = max(0, (x-fw*.12)/w), max(0, (y-fh*.18)/h)
                    c, d = min(1, (x+fw*1.12)/w), min(1, (y+fh*1.15)/h)
                    faces.append([float(a), float(b), float(c-a), float(d-b)])
                small = np.asarray(image.resize((96, 128))).astype(float)/255
                gray = small.mean(2)
                top = gray[:51]
                smooth = np.abs(np.diff(top, axis=0)).mean()+np.abs(np.diff(top, axis=1)).mean()
                hsv = cv2.cvtColor((small*255).astype(np.uint8), cv2.COLOR_RGB2HSV)
                upper_bright = float(top.mean())
                sky = upper_bright > .647 and smooth < .051 and not faces
                aspect = w/h
                row = [gray.mean(), gray.std(), (small[:,:,0]-small[:,:,2]).mean(),
                       hsv[:,:,1].mean()/255, float(aspect < .85), float(aspect > 1.15),
                       min(aspect, 3)/3, sum(b[2]*b[3] for b in faces),
                       min(len(faces), 10)/10, upper_bright, max(0, 1-smooth*8),
                       float(sky), 0, np.quantile(gray,.95)-np.quantile(gray,.05),
                       small.std(axis=(0,1)).mean(), 0]
                self._analysis[key] = (row, {'path':key, 'width':w, 'height':h,
                                             'faces':faces, 'skyEligible':bool(sky)})
            row, photo = self._analysis[key]
            rows.append(row)
            photos.append(photo)
        feature = np.asarray(rows, np.float32).mean(0)
        feature[12] = len(paths)/6
        feature[15] = np.std([r[6] for r in rows])
        return feature, photos

    @torch.inference_mode()
    def candidates(self, features, album_id, count=4, temperature=.85, seed=0, excludeThemes=None):
        if not bool(self.fitted):
            raise RuntimeError('Router requires training-only fitted weights')
        values = torch.as_tensor(features, dtype=torch.float32)
        logits = self(values).cpu().numpy()
        if features[11] <= 0:
            logits[THEMES.index('sky_bleed')] = -1e9
        excluded=set(excludeThemes or [])
        eligible=[i for i,t in enumerate(THEMES) if logits[i]>-1e8 and t not in excluded]
        if not eligible:
            eligible=[i for i,t in enumerate(THEMES) if logits[i]>-1e8 and t!=next(iter(excludeThemes or []),None)]
        logits[[i for i in range(len(THEMES)) if i not in eligible]]=-1e9
        recent = self.memory.get(album_id, [])[-3:]
        for name in recent:
            logits[THEMES.index(name)] -= .8
        probability = np.exp((logits-logits.max())/max(.15, temperature))
        probability /= probability.sum()
        rng = np.random.default_rng(seed)
        indices = rng.choice(len(THEMES), min(count, np.count_nonzero(probability)),
                             replace=False, p=probability)
        self.memory[album_id] = [THEMES[i] for i in indices[:1]]+recent[:2]
        return [{'theme':THEMES[i], 'probability':float(probability[i])} for i in indices]

    def fit_rankings(self, features, utilities, epochs=160):
        """Soft targets from the frozen certified critic's training-album scores."""
        x = torch.as_tensor(np.asarray(features), dtype=torch.float32)
        y = torch.as_tensor(np.asarray(utilities), dtype=torch.float32)
        self.feature_mean.copy_(x.mean(0))
        self.feature_std.copy_(x.std(0).clamp_min(.05))
        optimizer = torch.optim.AdamW(self.net.parameters(), lr=.003, weight_decay=.02)
        losses = []
        self.train()
        for _ in range(epochs):
            prediction = self(x)
            observed = torch.isfinite(y)
            masked = prediction.masked_fill(~observed, -1e8)
            target = torch.softmax(y.masked_fill(~observed, -1e8)*2, 1)
            loss = -(target*torch.log_softmax(masked, 1)).sum(1).mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            losses.append(float(loss.detach()))
        self.fitted.fill_(True)
        self.eval()
        return {'epochs':epochs, 'finalLoss':losses[-1], 'albumCount':len(x),
                'supervision':'certified critic preferences on training albums only',
                'independentSemanticLabels':False}


class ShiYeV4AestheticCritic(nn.Module):
    """Frozen ImageNet MobileNetV3-Small visual encoder + learned ordinal head."""
    def __init__(self, pretrained=True):
        super().__init__()
        backbone = mobilenet_v3_small(weights=None)
        if pretrained:
            if not PRETRAINED.is_file():
                raise FileNotFoundError(f'Local pretrained weights missing: {PRETRAINED}')
            backbone.load_state_dict(torch.load(PRETRAINED, map_location='cpu', weights_only=True))
        self.encoder = backbone.features
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.head = nn.Sequential(nn.LayerNorm(576), nn.Linear(576,128), nn.SiLU(),
                                  nn.Dropout(.15), nn.Linear(128,1))
        self.register_buffer('center', torch.tensor(0.))
        self.register_buffer('scale', torch.tensor(1.))
        self.register_buffer('temperature', torch.tensor(1.))
        for parameter in self.encoder.parameters():
            parameter.requires_grad = False
        self.encoder.eval()

    def train(self, mode=True):
        super().train(mode)
        self.encoder.eval()
        return self

    def encode(self, images):
        return self.pool(self.encoder(images)).flatten(1)

    def forward(self, images):
        return self.head(self.encode(images)).squeeze(-1)

    def from_features(self, features):
        return self.head(features).squeeze(-1)

    def score(self, raw):
        return 100*torch.sigmoid((raw-self.center)/(self.scale*self.temperature).clamp_min(.001))

    @torch.inference_mode()
    def rank(self, paths):
        self.eval()
        raw = self(torch.stack([page_tensor(p) for p in paths]))
        scores = self.score(raw).cpu().numpy()
        return sorted([{'path':str(path), 'score':float(score)}
                       for path,score in zip(paths,scores)], key=lambda row:-row['score'])


def cluster_bootstrap_gate(candidate, baseline, groups, seed=4702, resamples=1000,
                           planned_looks=3):
    """Paired album-cluster bootstrap; finite planned-look correction.

    Empirical confidence bounds are not distribution-free certificates, and
    certify weak-label ordering rather than human aesthetic preference.
    """
    candidate = np.asarray(candidate, float)
    baseline = np.asarray(baseline, float)
    names = sorted(set(groups))
    if len(names) < 3:
        raise ValueError('Gate needs at least three independent validation albums')
    new = np.array([candidate[np.asarray(groups)==g].mean() for g in names])
    old = np.array([baseline[np.asarray(groups)==g].mean() for g in names])
    rng = np.random.default_rng(seed)
    draws = rng.integers(len(names), size=(resamples,len(names)))
    q = .05/(planned_looks*2)
    lower = float(np.quantile(new[draws].mean(1), q))
    delta = float(np.quantile((new-old)[draws].mean(1), q))
    return {'accepted':bool(lower>.5 and delta>0), 'pairAccuracyLCB':lower,
            'improvementLCB':delta, 'candidateAccuracy':float(new.mean()),
            'incumbentAccuracy':float(old.mean()), 'resamples':resamples,
            'unit':'album/event clusters', 'clusterCount':len(names),
            'plannedLooks':planned_looks, 'lowerQuantile':q,
            'nominalConfidence':.95, 'claim':'empirical finite bootstrap evidence on weak labels'}


def load_brain(path=ROOT/'checkpoints/plog_v4_critic.pt'):
    checkpoint = torch.load(path, map_location='cpu', weights_only=False)
    critic = ShiYeV4AestheticCritic(pretrained=False)
    critic.load_state_dict(checkpoint['critic'])
    router = ContentAwareV4Router()
    router.load_state_dict(checkpoint['router'])
    critic.eval()
    router.eval()
    return router, critic


@torch.inference_mode()
def rank_rendered_proposals(critic, proposals):
    """Attach genuine calibrated forwards to renderer-produced proposal paths.

    Callers must enforce geometric/face safety in the renderer before ranking.
    This helper never substitutes a handcrafted design score for model output.
    It intentionally has no tier labels or access to the training manifest.
    """
    if len(proposals) < 2:
        raise ValueError('Need at least two actual rendered proposals')
    critic.eval()
    tensors = torch.stack([page_tensor(p['path']) for p in proposals])
    raw = critic(tensors)
    scores = critic.score(raw).cpu().tolist()
    enriched = [dict(proposal, criticScore=float(score))
                for proposal, score in zip(proposals, scores)]
    return sorted(enriched, key=lambda row:-row['criticScore'])
