"""Measure actual opaque photo pixels, separately from layout bounding boxes."""
from functools import lru_cache
import base64,io
import numpy as np
from PIL import Image,ImageDraw,ImageChops

@lru_cache(maxsize=512)
def matte(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri.split(',',1)[1]))).convert('RGBA').getchannel('A')

def photo_coverage(layout):
    scale=.25;w,h=round(layout['width']*scale),round(layout['height']*scale)
    canvas=Image.new('L',(w,h))
    for f in layout['photos']:
        layer=Image.new('L',(w,h));x,y,bw,bh=f.get('cutoutBox',f['image']) if f.get('cutoutUrl') else f['image']
        if f.get('cutoutUrl'):
            a=matte(f['cutoutUrl']).resize((max(1,round(bw*scale)),max(1,round(bh*scale))),Image.Resampling.BILINEAR)
            layer.paste(a,(round(x*scale),round(y*scale)))
        else:
            fx,fy,fw,fh=f['box'];right=min(x+bw,fx+fw);bottom=min(y+bh,fy+fh);x=max(x,fx);y=max(y,fy)
            if right>x and bottom>y:ImageDraw.Draw(layer).rectangle((x*scale,y*scale,right*scale,bottom*scale),fill=255)
        fx,fy,fw,fh=f['box'];layer=layer.rotate(-f.get('rotation',0),center=((fx+fw/2)*scale,(fy+fh/2)*scale),resample=Image.Resampling.BILINEAR)
        canvas=ImageChops.lighter(canvas,layer)
    a=np.asarray(canvas)>128
    center=a[round(h*.12):round(h*.90),round(w*.05):round(w*.95)]
    return float(a.mean()),float(center.mean())


def layout_whitespace(layout):
    """Occupied paper union; transparent cutout margins are genuinely empty.

    Same photo opacity threshold/resolution as photo_coverage. Type corridors
    remain conservative occupied boxes, rather than counting holes in glyphs.
    """
    from backend.models.plog_page_geometry import text_bounds
    w,h=round(layout['width']/4),round(layout['height']/4);canvas=Image.new('L',(w,h))
    for f in layout['photos']:
        layer=Image.new('L',(w,h));x,y,fw,fh=f['box']
        if f.get('cutoutUrl'):
            mask=matte(f['cutoutUrl']).resize((max(1,round(fw/4)),max(1,round(fh/4))),Image.Resampling.BILINEAR);layer.paste(mask,(round(x/4),round(y/4)))
        else:ImageDraw.Draw(layer).rectangle((x/4,y/4,(x+fw)/4,(y+fh)/4),fill=255)
        layer=layer.rotate(-f.get('rotation',0),center=((x+fw/2)/4,(y+fh/2)/4),resample=Image.Resampling.BILINEAR);canvas=ImageChops.lighter(canvas,layer)
    draw=ImageDraw.Draw(canvas)
    boxes=[text_bounds(t) for t in layout['texts']]+[l['box'] for l in layout['links'] if l.get('box')]+[s['box'] for s in layout['stickers']]+[d['box'] for d in layout.get('doodleGroups',[])]
    for x,y,bw,bh in boxes:draw.rectangle((x/4,y/4,(x+bw)/4,(y+bh)/4),fill=255)
    return float((np.asarray(canvas)<=128).mean())
