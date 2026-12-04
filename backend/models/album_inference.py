"""Local neural inference for detected person regions and object workflow stages."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import cv2
from PIL import Image
import torch
from torch import nn
import torch.nn.functional as F

from backend.models.photo_analyzer import detect_faces

VERSION = 3


def pixel_descriptor(image):
    rgb = np.asarray(image.resize((40,40),Image.Resampling.BILINEAR),dtype=np.float32)/255
    lum = rgb @ np.array([.299,.587,.114],dtype=np.float32)
    dy,dx = np.gradient(lum)
    geo = np.stack((lum,np.hypot(dx,dy))).reshape(2,4,10,4,10).mean((2,4)).flatten()
    hsv = np.asarray(image.resize((32,32)).convert('HSV'),dtype=np.uint8)
    histogram = np.concatenate([np.histogram(hsv[:,:,i],bins=(12 if i==0 else 10),range=(0,256))[0]
                                for i in range(3)]).astype(np.float32)/1024
    return F.normalize(torch.from_numpy(np.concatenate((geo,histogram))).float(),dim=0)


def crop_region(image, box):
    x,y,w,h=box
    iw,ih=image.size
    left = max(0,min(iw-1,int(x*iw)))
    top = max(0,min(ih-1,int(y*ih)))
    right = max(left+1,min(iw,int((x+w)*iw)))
    bottom = max(top+1,min(ih,int((y+h)*ih)))
    return image.crop((left,top,right,bottom))


def person_crops(image, box):
    x,y,w,h=box
    head=crop_region(image,box)
    torso=crop_region(image,(x-w*.35,y+h*.96,w*1.70,max(h*.9,min(1-y-h,h*1.7))))
    return head,torso


def person_feature(head,torso):
    return torch.cat((pixel_descriptor(head),pixel_descriptor(torso)))


def detect_person_fallbacks(image, existing_face_boxes):
    """HOG observations are body hypotheses, never relabelled as detected faces."""
    sample=image.copy();sample.thumbnail((1000,1000))
    rgb=np.asarray(sample.convert('RGB'));height,width=rgb.shape[:2]
    if min(height,width)<128:return []
    detector=cv2.HOGDescriptor()
    detector.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    rectangles,weights=detector.detectMultiScale(rgb[:,:,::-1].copy(),winStride=(4,4),padding=(16,16),scale=1.03,hitThreshold=0,groupThreshold=1)
    def overlap(a,b):
        x=max(a[0],b[0]);y=max(a[1],b[1]);w=max(0,min(a[0]+a[2],b[0]+b[2])-x);h=max(0,min(a[1]+a[3],b[1]+b[3])-y)
        return w*h/max(1e-8,a[2]*a[3]+b[2]*b[3]-w*h)
    candidates=[]
    for raw,weight in zip(rectangles,weights):
        x,y,w,h=[float(v) for v in raw];score=float(weight)
        body=(x/width,y/height,w/width,h/height)
        if score<1.0 or h/w<1.25 or not .015<=body[2]*body[3]<=.85:continue
        head=(body[0]+body[2]*.25,body[1],body[2]*.5,body[3]*.18)
        torso=(body[0]+body[2]*.1,body[1]+body[3]*.20,body[2]*.8,body[3]*.38)
        if any(overlap(body,face)>=.2 or overlap(head,face)>=.2 or (body[0]<=face[0]+face[2]/2<=body[0]+body[2] and body[1]<=face[1]+face[3]/2<=body[1]+body[3]) for face in existing_face_boxes):continue
        candidates.append({'body_box':body,'head_box':head,'torso_box':torso,'weight':score,'detector':'body_fallback'})
    kept=[]
    for candidate in sorted(candidates,key=lambda c:-c['weight']):
        if not any(overlap(candidate['body_box'],other['body_box'])>.35 for other in kept):kept.append(candidate)
    return kept


class EdgeGATLayer(nn.Module):
    def __init__(self, dim):
        super().__init__()
        self.values=nn.Linear(dim,dim,bias=False)
        self.keys=nn.Linear(dim,dim,bias=False)
        self.queries=nn.Linear(dim,dim,bias=False)
        self.edge_bias=nn.Linear(3,1,bias=False)
        self.norm=nn.LayerNorm(dim)

    def forward(self,x,edges,mask):
        scores=self.queries(x)@self.keys(x).transpose(-1,-2)/x.size(-1)**.5
        scores=(scores+self.edge_bias(edges).squeeze(-1)).masked_fill(~mask,-1e4)
        return self.norm(x+scores.softmax(-1)@self.values(x))


class PersonEdgeGAT(nn.Module):
    """Link head for an album graph whose nodes are local face/torso observations."""

    def __init__(self):
        super().__init__()
        self.project=nn.Sequential(nn.Linear(128,64),nn.LayerNorm(64),nn.GELU())
        self.gat=nn.ModuleList(EdgeGATLayer(64) for _ in range(3))
        self.link=nn.Sequential(nn.Linear(64*2+3,96),nn.GELU(),nn.Dropout(.12),nn.Linear(96,1))

    def forward(self,features,views,graph=True,apparel=True):
        x=features if apparel else torch.cat((features[:,:,:64],torch.zeros_like(features[:,:,64:])),dim=-1)
        f,t=x.split(64,dim=-1)
        face=f@f.transpose(-1,-2)
        clothes=t@t.transpose(-1,-2)
        same=views.unsqueeze(-1)==views.unsqueeze(-2)
        edges=torch.stack((face,clothes,same.float()),dim=-1)
        eye=torch.eye(x.size(1),dtype=torch.bool,device=x.device)
        h=self.project(x)
        if graph:
            for layer in self.gat:
                h=layer(h,edges,~same|eye)
        a,b=h.unsqueeze(1),h.unsqueeze(2)
        return self.link(torch.cat(((a-b).abs(),a*b,edges),dim=-1)).squeeze(-1)


def load_album_model(path, architecture):
    if not Path(path).is_file():
        return None
    weights=torch.load(path,map_location='cpu',weights_only=True)
    if weights.get('featureVersion') != VERSION:
        return None
    model=architecture()
    model.load_state_dict(weights['model_state_dict'])
    return model.eval()


@torch.inference_mode()
def infer_people(model,photos,precomputed_faces=None):
    nodes, descriptors, views=[],[],[]
    for view,(image,meta) in enumerate(photos):
        boxes,source=(precomputed_faces[view] if precomputed_faces is not None else detect_faces(image))
        regions=[{'head_box':box,'detector':source} for box in boxes[:16]]+detect_person_fallbacks(image,boxes)
        for region in regions[:24]:
            box=region['head_box']
            head,torso=person_crops(image,box)
            if 'torso_box' in region:torso=crop_region(image,region['torso_box'])
            descriptors.append(person_feature(head,torso))
            views.append(view)
            nodes.append({'photoId':meta['id'],'boxId':f"{meta['id']}:{len(nodes)}",
                          'box':dict(zip('xywh',box)),'detector':region['detector'],
                          'bodyBox':region.get('body_box'),'bodyDetectionWeight':region.get('weight')})
    if not nodes:
        return {'detections':[],'matches':[]}
    x=torch.stack(descriptors)[None]
    v=torch.tensor(views)[None]
    p=model(x,v).sigmoid()[0]
    bars=[]
    for a in range(len(nodes)):
        for b in range(a+1,len(nodes)):
            if views[a]!=views[b] and p[a,b] >= .5:
                bars.append((float(p[a,b]),a,b))
    # Cannot-link applies to whole connected tracks, including indirect graph links.
    groups=[{idx} for idx in range(len(nodes))]
    matches=[]
    for score,a,b in sorted(bars,reverse=True):
        ga,gb=groups[a],groups[b]
        if ga is gb or {views[i] for i in ga}&{views[i] for i in gb}:
            continue
        combined=ga|gb
        for i in combined: groups[i]=combined
        matches.append({'from':nodes[a]['boxId'],'to':nodes[b]['boxId'],'confidence':score})
    for i,row in enumerate(nodes):
        row['trackId']=f'person-{min(groups[i])+1}'
    return {'detections':nodes,'matches':matches}
