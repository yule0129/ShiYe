"""Pixel-based photo analysis and cross-view story roles."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from threading import local

import numpy as np
from PIL import Image, ImageOps
import torch

try:
    import cv2
except ImportError:
    cv2 = None

ROOT = Path(__file__).resolve().parents[2]
FACE_MODEL = ROOT / "checkpoints/face_detection_yunet_2023mar.onnx"
_detectors = local()
Box = tuple[float, float, float, float]


def rgb_lab(rgb):
    rgb = np.asarray(rgb, dtype=np.float32) / 255
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    xyz = linear @ np.array([[.4124564, .2126729, .0193339],
                             [.3575761, .7151522, .1191920],
                             [.1804375, .0721750, .9503041]])
    xyz /= [.95047, 1, 1.08883]
    f = np.where(xyz > .008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116*f[..., 1]-16, 500*(f[..., 0]-f[..., 1]), 200*(f[..., 1]-f[..., 2])], axis=-1)


def clustered_colors(im):
    rgb = np.asarray(im.resize((42, 42), Image.Resampling.BOX)).reshape(-1, 3)
    lab = rgb_lab(rgb)
    centers = lab[np.argsort(lab[:, 0])[np.linspace(80, len(rgb)-81, 5).astype(int)]]
    labels = np.zeros(len(rgb), dtype=int)
    for _ in range(8):
        labels = ((lab[:, None] - centers) ** 2).sum(axis=2).argmin(axis=1)
        centers = np.array([lab[labels == k].mean(axis=0) if np.any(labels == k) else center
                            for k, center in enumerate(centers)])
    groups = [rgb[labels == k] for k in range(len(centers))]
    return [(tuple(np.rint(group.mean(axis=0)).astype(int).tolist()), len(group)/len(rgb))
            for group in sorted(groups, key=len, reverse=True) if len(group)]


def detect_faces(im):
    if cv2 is None:
        return [], 'saliency_only'
    sample = im.copy()
    sample.thumbnail((720, 720))
    rgb = np.asarray(sample)
    h, w = rgb.shape[:2]
    if not hasattr(_detectors, 'yunet'):
        _detectors.yunet = (cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (320, 320), .58, .3)
                            if FACE_MODEL.is_file() else None)
        _detectors.frontal = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        _detectors.profile = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_profileface.xml')
    detections = []
    if _detectors.yunet is not None and min(w, h) >= 32:
        _detectors.yunet.setInputSize((w, h))
        _, faces = _detectors.yunet.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        if faces is not None:
            detections.extend(faces[:, :4].tolist())
    if not detections and min(w, h) >= 28:
        if max(w, h) > 480:
            scale = 480 / max(w, h)
            rgb = cv2.resize(rgb, (max(1, int(w*scale)), max(1, int(h*scale))))
        hh, ww = rgb.shape[:2]
        gray = cv2.equalizeHist(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))
        for detector, plane, flipped in [
            (_detectors.frontal, gray, False),
            (_detectors.profile, gray, False),
            (_detectors.profile, cv2.flip(gray, 1), True),
        ]:
            for x, y, bw, bh in detector.detectMultiScale(plane, 1.13, 5, minSize=(24, 24)):
                x = ww - x - bw if flipped else x
                detections.append((x*w/ww, y*h/hh, bw*w/ww, bh*h/hh))
    boxes = []
    for x, y, bw, bh in detections:
        x1, y1 = np.clip([(x - bw*.15)/w, (y - bh*.20)/h], 0, 1)
        x2, y2 = np.clip([(x + bw*1.15)/w, (y + bh*1.12)/h], 0, 1)
        if x2 > x1 and y2 > y1:
            boxes.append(tuple(map(float, (x1, y1, x2-x1, y2-y1))))
    return boxes, 'detector' if boxes else 'saliency_fallback'


@dataclass
class Photo:
    id: str
    image: Image.Image
    ratio: float
    aspect: str
    sharpness: float
    brightness: float
    warmth: float
    saliency: Box
    faces: list[Box]
    face_source: str
    colors: list
    member: str = ''
    member_name: str = ''
    member_color: str = ''
    caption: str = ''
    preferred: bool = False
    event_date: str = ''

    def metadata(self):
        return {'id': self.id, 'aspect': self.aspect, 'aspectRatio': self.ratio,
                'resolution': list(self.image.size), 'sharpness': self.sharpness,
                'brightness': self.brightness, 'warmth': self.warmth,
                'light': 'dark' if self.brightness < .30 else 'bright' if self.brightness > .65 else 'mid',
                'saliencyBox': dict(zip('xywh', self.saliency)),
                'faceBoxes': [dict(zip('xywh', b)) for b in self.faces],
                'faceSource': self.face_source,
                'palette': [{'rgb': rgb, 'weight': weight} for rgb, weight in self.colors]}


def analyze_photo(im, metadata):
    im = ImageOps.exif_transpose(im).convert('RGB')
    w, h = im.size
    ratio = w / h
    aspect = 'landscape' if ratio > 1.15 else 'portrait' if ratio < .87 else 'square'
    probe = np.asarray(im.resize((96, 96), Image.Resampling.BILINEAR), dtype=np.float32) / 255
    gray = probe @ np.array([.2126, .7152, .0722])
    dy, dx = np.gradient(gray)
    sharpness = float(np.mean(dx**2 + dy**2))
    yy, xx = np.mgrid[:96, :96] / 95
    center = np.exp(-((xx-.5)**2 + (yy-.46)**2) / .19)
    rgb_mean = probe.mean(axis=(0, 1))
    saliency = center * (.10 + np.hypot(dx, dy) + np.linalg.norm(probe-rgb_mean, axis=2))
    cx = float(np.average(xx, weights=saliency))
    cy = float(np.average(yy, weights=saliency))
    box = (cx-.24, cy-.26, .48, .52)
    faces, source = detect_faces(im)
    if not faces:
        r, g, b = probe.transpose(2, 0, 1)
        skin = (r > .22) & (r > g+.035) & (g > b-.025) & (r-b < .46)
        weights = saliency * skin * (yy < .73)
        fx, fy = ((float(np.average(xx, weights=weights)), float(np.average(yy, weights=weights)))
                  if (weights > 0).sum() > 45 else (cx, cy))
        faces = [(max(0, min(.62, fx-.19)), max(0, min(.57, fy-.22)), .38, .43)]
    return Photo(str(metadata['id']), im, ratio, aspect, sharpness, float(gray.mean()),
                 float(rgb_mean[0]-rgb_mean[2]), box, faces, source, clustered_colors(im),
                 str(metadata.get('uploaderId') or ''), str(metadata.get('memberName') or ''),
                 str(metadata.get('memberColor') or ''), str(metadata.get('caption') or ''),
                 bool(metadata.get('preferred')),str(metadata.get('eventDate') or ''))


def load_story_model(checkpoint, device='cpu'):
    from backend.models.e2e_ca_event_net import E2ECAEventNet
    model = E2ECAEventNet(pretrained=False).to(device)
    weights = torch.load(checkpoint, map_location=device, weights_only=False)['model_state_dict']
    if any(name.startswith('relation_attention.') for name in weights):
        model.enable_relation_attention()
    missing, unexpected = model.load_state_dict(weights, strict=False)
    if unexpected or any(not name.startswith('relation_geometry.') for name in missing):
        raise RuntimeError(f'Incompatible event checkpoint: {missing}, {unexpected}')
    return model.eval()


@torch.inference_mode()
def album_pair_rows(photos, model):
    photo_count = len(photos)
    indices = list(combinations(range(photo_count), 2))
    pair_rows = []
    if model is not None and indices:
        rgb = np.stack([np.asarray(p.image.resize((224, 224), Image.Resampling.BILINEAR))
                        for p in photos])
        device = next(model.parameters()).device
        x = torch.from_numpy(rgb).to(device=device, dtype=torch.float32).permute(0, 3, 1, 2) / 255
        x = (x - x.new_tensor([.485, .456, .406])[None, :, None, None]) / x.new_tensor([.229, .224, .225])[None, :, None, None]
        encoding = model.encode_hierarchy(x)
        left, right = zip(*indices)
        take = lambda rows, ids: tuple(t[list(ids)] for t in rows)
        affinity, relation, *_ = model.forward_encoded(
            take(encoding, left), take(encoding, right), x[list(left)], x[list(right)])
        pair_rows = list(zip(indices, affinity.sigmoid().cpu().tolist(),
                             relation.softmax(-1).cpu().tolist()))

    return pair_rows


def story_roles(photos, model, pair_rows=None):
    photo_count = len(photos)
    if pair_rows is None:
        pair_rows = album_pair_rows(photos, model)
    connectivity = [0.] * photo_count
    for (i, j), affinity, _ in pair_rows:
        connectivity[i] += affinity / max(1, photo_count-1)
        connectivity[j] += affinity / max(1, photo_count-1)
    quality = [connectivity[i] + .22*np.tanh(p.sharpness*650)
               + .24*(1-abs(p.brightness-.48)) + .20*(p.face_source == 'detector')
               for i, p in enumerate(photos)]
    hero = max(range(photo_count), key=lambda i: (photos[i].preferred, quality[i]))
    links = []
    for (i, j), affinity, probabilities in pair_rows:
        if not photos[i].member or not photos[j].member or photos[i].member == photos[j].member:
            continue
        kind = int(np.argmax(probabilities))
        if kind and affinity >= .50:
            links.append({'from': i, 'to': j, 'kind': ('duplicate', 'closeup', 'bts', 'reverse')[kind],
                          'confidence': float(affinity*probabilities[kind]), 'affinity': affinity})
    links.sort(key=lambda link: link['confidence'], reverse=True)
    detail = next((j if i == hero else i for (i, j), affinity, probs in sorted(
        pair_rows, key=lambda row: row[1]*row[2][1], reverse=True)
        if hero in (i, j) and int(np.argmax(probs)) == 1 and affinity >= .50), None)
    return {'hero': hero, 'detail': detail, 'links': links}


def foreground_sticker(photo):
    """Extract a real foreground with GrabCut, preserving every protected face."""
    import base64
    import io
    from PIL import ImageFilter
    if hasattr(photo, '_foreground_sticker'):
        return photo._foreground_sticker
    if hasattr(photo.image,'_plog_foreground_sticker'):
        photo._foreground_sticker=photo.image._plog_foreground_sticker
        return photo._foreground_sticker
    photo._foreground_sticker = None
    photo.image._plog_foreground_sticker=None
    if cv2 is None:
        return None
    image = photo.image.copy()
    image.thumbnail((480, 480), Image.Resampling.LANCZOS)
    arr = np.asarray(image)
    h, w = arr.shape[:2]
    if min(h, w) < 80:
        return None
    # Color distance, central saliency, and detected heads seed the mask.
    border = np.concatenate([arr[:8].reshape(-1,3),arr[-8:].reshape(-1,3),arr[:,:8].reshape(-1,3),arr[:,-8:].reshape(-1,3)])
    background = np.median(border,axis=0)
    yy,xx = np.mgrid[:h,:w]
    central = np.exp(-(((xx/w-.5)/.35)**2+((yy/h-.48)/.43)**2))
    distance = np.linalg.norm(arr.astype(float)-background,axis=2)
    mask = np.where((central>.25)&(distance>18),cv2.GC_PR_FGD,cv2.GC_PR_BGD).astype('uint8')
    mask[:5]=mask[-5:]=cv2.GC_BGD
    mask[:,:5]=mask[:,-5:]=cv2.GC_BGD
    cx,cy,sw,sh=photo.saliency
    mask[int(max(.15,cy)*h):int(min(.85,cy+sh)*h),int(max(.15,cx)*w):int(min(.85,cx+sw)*w)]=cv2.GC_PR_FGD
    for fx,fy,fw,fh in photo.faces:
        x1,y1,x2,y2=int(fx*w),int(fy*h),int((fx+fw)*w),int((fy+fh)*h)
        mask[max(0,y1):min(h,y2),max(0,x1):min(w,x2)]=cv2.GC_PR_FGD
        cv2.ellipse(mask,(int((x1+x2)/2),int((y1+y2)/2)),(max(1,int((x2-x1)*.3)),max(1,int((y2-y1)*.32))),0,0,360,cv2.GC_FGD,-1)
    try:
        cv2.grabCut(cv2.cvtColor(arr,cv2.COLOR_RGB2BGR),mask,None,np.zeros((1,65)),np.zeros((1,65)),3,cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    from backend.models.plog_foreground import foreground_alpha,clean_alpha,cutout_quality
    neural=foreground_alpha(image)
    # Never paint detector rectangles into the matte: that created square
    # black/white patches. Reject an extraction that loses a detected face.
    candidates=[]
    if neural is not None:candidates.append(('u2netp_hysteresis',np.asarray(neural)))
    candidates.append(('grabcut_hysteresis',clean_alpha(((mask==cv2.GC_FGD)|(mask==cv2.GC_PR_FGD)).astype('float32'))))
    alpha=None;method=None;quality=None;checks=[]
    for name,clean in candidates:
        measured=cutout_quality(clean,image);check=dict(method=name,**measured);checks.append(check)
        if not measured['valid']:continue
        fraction=float((clean>128).mean())
        if not .08<fraction<.92:continue
        if name.startswith('grabcut'):
            ys,xs=np.nonzero(clean>128)
            # A nearly full-scene GrabCut contour is a ragged photograph,
            # rather than a usable subject sticker. Keep the original photo.
            if len(xs) and (xs.max()-xs.min())/w>.60 and (ys.max()-ys.min())/h>.65:
                check.update(valid=False,reasons=check['reasons']+['scene_fragment_instead_of_subject'])
                continue
        intact=True
        for fx,fy,fw,fh in photo.faces if photo.face_source=='detector' else []:
            x1,y1,x2,y2=max(0,int(fx*w)),max(0,int(fy*h)),min(w,int((fx+fw)*w)),min(h,int((fy+fh)*h))
            dx=max(1,int((x2-x1)*.16));dy=max(1,int((y2-y1)*.16))
            if x2>x1+2*dx and y2>y1+2*dy and np.mean(clean[y1+dy:y2-dy,x1+dx:x2-dx]>128)<.97:intact=False;break
        if intact:alpha=clean;method=name;quality=measured;break
        check.update(valid=False,reasons=check['reasons']+['protected_face_not_preserved'])
    photo._cutout_checks=checks
    if alpha is None:return None
    fraction=float((alpha>128).mean())
    # Keep full coordinates so face projection and browser geometry stay exact.
    original=Image.fromarray(alpha)
    outline=original.filter(ImageFilter.MaxFilter(11))
    sticker=Image.new('RGBA',(w,h),'white')
    sticker.putalpha(outline)
    rgb=np.asarray(image).copy();core=alpha>=245
    if core.any():
        distance,labels=cv2.distanceTransformWithLabels((~core).astype('uint8'),cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
        lookup=np.zeros((int(labels.max())+1,3),'uint8');lookup[labels[core]]=rgb[core]
        fringe=(alpha>0)&(alpha<245)&(distance<=3.5);rgb[fringe]=lookup[labels[fringe]]
    subject_image=Image.fromarray(rgb).convert('RGBA');subject_image.putalpha(original)
    rgba=subject_image.copy()
    sticker.alpha_composite(rgba)
    stream=io.BytesIO();sticker.save(stream,format='PNG')
    photo._foreground_sticker={'image':sticker,'subjectImage':subject_image,'alphaMask':original,'url':'data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode(), 'foregroundFraction':fraction,'method':method,'admission':quality}
    photo.image._plog_foreground_sticker=photo._foreground_sticker
    return photo._foreground_sticker
