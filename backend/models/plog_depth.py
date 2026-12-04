"""Prepare conservative, reusable local foreground mattes for the browser renderer."""
from functools import lru_cache
from pathlib import Path
import hashlib
import cv2
import numpy as np
from PIL import Image
from backend.models.plog_foreground import foreground_alpha, cutout_quality

@lru_cache(maxsize=96)
def matte(path, modified):
    with Image.open(path) as source:
        image = source.convert('RGB')
        image.thumbnail((640,640), Image.Resampling.LANCZOS)
    try:
        alpha = foreground_alpha(image)
    except (OSError, RuntimeError, ImportError):
        return None
    if alpha is None:
        return None
    quality = cutout_quality(alpha,image)
    if not quality.get('valid') or not .12 <= quality['foregroundFraction'] <= .65:
        return None
    values = np.asarray(alpha)
    count, labels, stats, _ = cv2.connectedComponentsWithStats((values>=128).astype('uint8'),8)
    if count<2:
        return None
    biggest=1+int(np.argmax(stats[1:,cv2.CC_STAT_AREA]))
    area=stats[biggest,cv2.CC_STAT_AREA]
    if area<values.size*.12 or area<.82*np.count_nonzero(values>=128):
        return None
    # Keep the feather next to the admitted component and discard distant islands.
    dominant=(labels==biggest).astype('uint8')
    dominant=cv2.dilate(dominant,np.ones((3,3),'uint8'))
    values=np.where(dominant,values,0).astype('uint8')
    face_band_top=int(stats[biggest,cv2.CC_STAT_TOP])
    if (values[:3]>128).sum()>.05*values.shape[1]:
        return None
    directory=Path(__file__).resolve().parents[2]/'results/plog_v4/runtime/mattes'
    directory.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(f'{path}:{modified}'.encode()).hexdigest()
    target=directory/f'{key}.png'
    Image.fromarray(values).save(target)
    return {'path':str(target),'top':face_band_top/values.shape[0],
            'fraction':float(area/values.size),'solidity':quality['solidity']}

def depth_inputs(photos, mode):
    if mode=='off':
        return photos
    return [{**photo,'depthMatte':matte(photo['path'],Path(photo['path']).stat().st_mtime_ns)}
            for photo in photos]
