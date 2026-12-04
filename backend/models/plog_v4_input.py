"""Source-identity deduplication: bytes, decoded pixels, then crop-aware SIFT."""
from pathlib import Path
import hashlib,json,sys
import cv2
import numpy as np
from PIL import Image,ImageOps

def unique_photo_indices(paths):
    seen=set();features=[];kept=[];removed=[];sift=cv2.SIFT_create(nfeatures=700)
    for i,path in enumerate(paths):
        with Image.open(path) as im:
            im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((720,720));rgb=np.asarray(im)
        sha=hashlib.sha256(rgb.tobytes()+str(rgb.shape).encode()).hexdigest()
        gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY);key,descriptor=sift.detectAndCompute(gray,None)
        duplicate=None
        if sha in seen:duplicate='identical_pixels'
        elif descriptor is not None:
            for old_key,old_desc,index,old_rgb in features:
                if old_desc is None:continue
                matches=cv2.BFMatcher().knnMatch(descriptor,old_desc,k=2)
                good=[pair[0] for pair in matches if len(pair)==2 and pair[0].distance<.7*pair[1].distance]
                if len(good)<35:continue
                h,mask=cv2.findHomography(np.float32([key[m.queryIdx].pt for m in good]),np.float32([old_key[m.trainIdx].pt for m in good]),cv2.RANSAC,3)
                if mask is not None and mask.sum()>=30 and mask.mean()>.86:
                    warped=cv2.warpPerspective(rgb,h,(old_rgb.shape[1],old_rgb.shape[0]))
                    valid=cv2.warpPerspective(np.ones(rgb.shape[:2],np.uint8),h,(old_rgb.shape[1],old_rgb.shape[0]))>0
                    if valid.sum()<.3*min(rgb.shape[0]*rgb.shape[1],old_rgb.shape[0]*old_rgb.shape[1]):continue
                    x=cv2.cvtColor(warped,cv2.COLOR_RGB2GRAY)[valid].astype(float)
                    y=cv2.cvtColor(old_rgb,cv2.COLOR_RGB2GRAY)[valid].astype(float)
                    residual=np.abs((x-y)-np.median(x-y)).mean()
                    correlation=np.corrcoef(x,y)[0,1]
                    if residual<9 and correlation>.97:
                        duplicate=f'crop_of_input_{index}';break
        if duplicate:removed.append({'index':i,'reason':duplicate});continue
        seen.add(sha);features.append((key,descriptor,i,rgb));kept.append(i)
    return {'kept':kept,'removed':removed,'inputCount':len(paths),'uniqueCount':len(kept)}

if __name__=='__main__':print(json.dumps(unique_photo_indices(json.loads(sys.stdin.read()))))
