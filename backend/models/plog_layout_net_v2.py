"""MobileNetV3 + multiscale spatial memory + 16 all-element decoder slots."""
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights

MAX_SLOTS=16
ELEMENT_TYPES=('empty','photo','cutout','text','decoration_group')

class ScrapbookAestheticLayoutNetV2(nn.Module):
    def __init__(self, version=5, pretrained=False):
        super().__init__();self.version=version;self.critic_calibration=None
        net=mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT if pretrained else None)
        self.encoder=net.features
        self.fpn=nn.ModuleList([nn.Conv2d(c,128,1) for c in (40,48,576)])
        self.position=nn.Parameter(torch.zeros(1,48,128));nn.init.trunc_normal_(self.position,std=.02)
        self.slots=nn.Parameter(torch.zeros(1,MAX_SLOTS,128));nn.init.trunc_normal_(self.slots,std=.02)
        self.decoder=nn.TransformerDecoder(nn.TransformerDecoderLayer(128,4,384,.1,batch_first=True,norm_first=True),4)
        self.element_geometry=nn.Linear(128,5)
        self.element_attributes=nn.Linear(128,3)
        self.element_types=nn.Linear(128,len(ELEMENT_TYPES))
        self.fuse=nn.Sequential(nn.Linear(384,160),nn.LayerNorm(160),nn.GELU(),nn.Dropout(.15))
        self.style_head=nn.Linear(160,5);self.carrier_head=nn.Linear(160,5)
        self.critic_head=nn.Linear(160,1);self.design_head=nn.Linear(160,4)
        if version>=7:
            self.critic_refinement=nn.Sequential(nn.Linear(160,48),nn.LayerNorm(48),nn.GELU(),nn.Linear(48,1))
            nn.init.zeros_(self.critic_refinement[-1].weight);nn.init.zeros_(self.critic_refinement[-1].bias)
        self.risk_head=nn.Linear(160,1)
        self.register_buffer('mean',torch.tensor([.485,.456,.406]).reshape(1,3,1,1))
        self.register_buffer('std',torch.tensor([.229,.224,.225]).reshape(1,3,1,1))
        self.freeze_backbone(warmup=True)

    def freeze_backbone(self,warmup):
        for i,block in enumerate(self.encoder):
            for p in block.parameters():p.requires_grad=not warmup and i>=6

    def train(self,mode=True):
        super().train(mode)
        # Preserve ImageNet BN running statistics on small correlated journal batches.
        for layer in self.encoder.modules():
            if isinstance(layer,nn.BatchNorm2d):layer.eval()
        return self

    def forward(self,pixels,geometry=None,mask=None):
        x=(pixels-self.mean)/self.std;levels=[]
        for i,block in enumerate(self.encoder):
            x=block(x)
            if i in (4,8,12):levels.append(x)
        memory=sum(nn.functional.interpolate(p(f),size=(8,6),mode='bilinear',align_corners=False) for p,f in zip(self.fpn,levels))/3
        memory=memory.flatten(2).transpose(1,2)+self.position
        tokens=self.decoder(self.slots.expand(len(pixels),-1,-1),memory)
        z=self.fuse(torch.cat((memory.mean(1),memory.amax(1),tokens.mean(1)),1))
        geom=self.element_geometry(tokens).sigmoid();attrs=self.element_attributes(tokens)
        xy=geom[:,:9,:2]-geom[:,:9,2:4]/2
        quality=self.critic_head(z).squeeze(-1)
        if hasattr(self,'critic_refinement'):quality=quality+self.critic_refinement(z).squeeze(-1)
        return {'elements':torch.cat((geom,attrs.sigmoid()),-1),'elementGeometry':geom,
                'attributes':attrs,'elementTypes':self.element_types(tokens),
                'layout':torch.cat((xy,geom[:,:9,2:4]),-1),'style':self.style_head(z),
                'carrier':self.carrier_head(z),'critic':quality,'quality':quality,
                'risk':self.risk_head(z).squeeze(-1),'design':self.design_head(z).sigmoid()}
