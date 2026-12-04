"""FastSAM instance-mask photo annotation. No line-generated proposals."""
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
_MODEL=None

def _overlap(a,b):
    inter=float(cv2.intersectConvexConvex(a['points'],b['points'])[0])
    return inter/max(1.,min(a['area'],b['area'])),inter/max(1.,a['area']+b['area']-inter)

def detect(path,ocr_boxes):
    global _MODEL
    import torch
    from ultralytics import FastSAM
    device='mps' if torch.backends.mps.is_available() else 'cpu'
    torch.set_num_threads(4)
    if _MODEL is None:_MODEL=FastSAM(str(Path(__file__).resolve().parents[1]/'dataset/pretrained/FastSAM-s.pt'))
    im=Image.open(path).convert('RGB');im.thumbnail((1000,1200));rgb=np.array(im);h,w=rgb.shape[:2]
    cache=Path(__file__).resolve().parents[1]/'results/plog_v4/fastsam_masks';cache.mkdir(exist_ok=True)
    import hashlib
    cp=cache/(hashlib.sha256(Path(path).read_bytes()).hexdigest()+'.npz')
    if cp.exists():
        z=np.load(cp);masks=z['masks'];scores=z['scores']
    else:
        result=_MODEL.predict(rgb[:,:,::-1].copy(),device=device,imgsz=640,retina_masks=True,conf=.20,iou=.85,verbose=False)[0]
        masks=(result.masks.data.cpu().numpy()>.5).astype(np.uint8) if result.masks is not None else np.zeros((0,h,w),np.uint8)
        scores=result.boxes.conf.cpu().numpy() if result.masks is not None else np.zeros(0)
        np.savez_compressed(cp,masks=masks,scores=scores)
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY);hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV);lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype(float)
    border=np.concatenate([lab[:max(1,h//25)].reshape(-1,3),lab[-max(1,h//25):].reshape(-1,3),lab[:,:max(1,w//25)].reshape(-1,3),lab[:,-max(1,w//25):].reshape(-1,3)])
    bg=np.median(border,axis=0);smooth=cv2.GaussianBlur(gray.astype(float),(0,0),3);variance=cv2.GaussianBlur((gray-smooth)**2,(0,0),3)
    paper=(np.linalg.norm(lab-bg,axis=2)<16)|((hsv[:,:,1]<35)&(variance<12))
    edges=cv2.Canny(gray,45,120)
    text=np.zeros((h,w),np.uint8)
    for x,y,bw,bh in ocr_boxes:cv2.rectangle(text,(int(x*w),int(y*h)),(int((x+bw)*w),int((y+bh)*h)),1,-1)
    candidates=[];reject={}
    def proposal(mask,score,method):
        contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
        if not contours:return
        contour=max(contours,key=cv2.contourArea);rect=cv2.minAreaRect(contour);(cx,cy),(rw,rh),angle=rect;area=rw*rh
        if area<1:return
        ar=max(rw,rh)/max(1,min(rw,rh));ratio=area/(w*h);rectangularity=cv2.contourArea(contour)/area
        reason=None
        if ar>2.8:reason='aspect'
        elif not .035<=ratio<=.58:reason='area'
        elif rectangularity<.72:reason='rectangularity'
        if reason:reject[reason]=reject.get(reason,0)+1;return
        points=cv2.boxPoints(rect).astype(np.float32);region=np.zeros((h,w),np.uint8);cv2.fillConvexPoly(region,points.astype(int),1);sel=region.astype(bool)
        if paper[sel].mean()>.55:reason='background'
        if text[sel].mean()>.22:reason='ocr'
        if reason:reject[reason]=reject.get(reason,0)+1;return
        hist=np.bincount((gray[sel]//8).ravel(),minlength=32).astype(float);hist/=max(1,hist.sum());entropy=float(-(hist*np.log2(hist+1e-10)).sum())
        edge=float(edges[sel].mean()/255)
        quality=float(score)*.35+rectangularity*.35+entropy/5*.2+min(1,edge*5)*.1
        if angle>45:angle-=90;rw,rh=rh,rw
        x,y,bw,bh=cv2.boundingRect(points)
        candidates.append(dict(cx=cx/w,cy=cy/h,w=rw/w,h=rh/h,rotation=float(angle),rotation_deg=float(angle),area_ratio=ratio,confidence=quality,aabb=[x/w,y/h,bw/w,bh/h],quad=(points/np.array([w,h])).tolist(),points=points,area=area,rectangularity=rectangularity,textureScore=entropy,edgeSupport=edge,method=method,maskConfidence=float(score)))
    for mask,score in zip(masks,scores):
        proposal(mask,float(score),'fastsam_mask')
        # Exactly one projection-valley split is permitted for a large instance.
        if mask.mean()>.55:
            ys,xs=np.where(mask);x0,x1=xs.min(),xs.max()+1;y0,y1=ys.min(),ys.max()+1
            crop=gray[y0:y1,x0:x1].astype(float);choices=[]
            for axis in (0,1):
                profile=np.abs(np.diff(crop,axis=axis)).mean(axis=1-axis);lo=int(len(profile)*.3);hi=int(len(profile)*.7)
                if hi>lo:
                    pos=lo+int(np.argmax(profile[lo:hi]));choices.append((profile[pos],axis,pos))
            if choices:
                strength,axis,pos=max(choices)
                if strength>15:
                    first=mask.copy();second=mask.copy()
                    if axis==0:first[y0+pos:]=0;second[:y0+pos]=0
                    else:first[:,x0+pos:]=0;second[:,:x0+pos]=0
                    proposal(first,float(score),'fastsam_single_boundary_split');proposal(second,float(score),'fastsam_single_boundary_split')
    filtered=[]
    for parent in candidates:
        children=[c for c in candidates if c is not parent and c['area']<parent['area']*.65 and c['confidence']>.6 and _overlap(parent,c)[0]>.90]
        distinct=[]
        for c in sorted(children,key=lambda c:-c['confidence']):
            if all(_overlap(c,d)[0]<=.65 for d in distinct):distinct.append(c)
        if len(distinct)<2:filtered.append(parent)
    kept=[]
    for c in sorted(filtered,key=lambda c:-c['confidence']):
        if all((lambda ov:ov[0]<=.65 and ov[1]<=.35)(_overlap(c,k)) for k in kept):kept.append(c)
    union=np.zeros((h,w),np.uint8)
    for c in kept:cv2.fillConvexPoly(union,c['points'].astype(int),1);c.pop('points');c.pop('area')
    return kept,float(union.mean()),dict(detector='FastSAM-s',device=device,instanceCount=len(masks),rejections=reject,selectedCount=len(kept))
