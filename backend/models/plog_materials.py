"""Shared, reproducible raster material assets for SVG and Pillow (schema 3)."""
import base64,hashlib,io
from functools import lru_cache
import numpy as np
from PIL import Image,ImageDraw,ImageFilter,ImageChops,ImageColor

def uri(im):
 b=io.BytesIO();im.save(b,format='PNG');return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
def decode(value):return Image.open(io.BytesIO(base64.b64decode(value.split(',',1)[1]))).convert('RGBA')
def seed(value):return int(hashlib.sha256(value.encode()).hexdigest()[:8],16)
@lru_cache(maxsize=32)
def paper(style,color,w,h):
 rng=np.random.default_rng(seed(style+color));y,x=np.mgrid[:h,:w];a=np.asarray(Image.new('RGB',(w,h),color),dtype=float)
 grain=rng.normal(0,1.3,(h,w));fiber=np.asarray(Image.fromarray(np.uint8(rng.uniform(0,255,(h//3+1,w//3+1)))).resize((w,h),Image.Resampling.BILINEAR),dtype=float)/40-3.2
 if style=='denim_cloud':grain+=1.7*np.sin((x+y)*np.pi/2)+1.1*np.sin((x-y)*np.pi/3)+fiber*.3
 elif style=='kraft_torn':grain+=fiber*1.4
 elif style=='film_polaroid':grain*=.7
 else:grain+=fiber*.4
 a=np.uint8(np.clip(a+grain[:,:,None],0,255));im=Image.fromarray(a)
 if style=='kraft_torn':
  mask=Image.new('L',(w,h));d=ImageDraw.Draw(mask);xx=list(range(24,w-24,9));points=[(i,18+int(rng.integers(-3,4))) for i in xx]+[(w-24,j) for j in range(18,h-18,9)]+[(i,h-18+int(rng.integers(-3,4))) for i in reversed(xx)]+[(24,j) for j in reversed(range(18,h-18,9))];d.polygon(points,fill=255)
  inner=np.asarray(Image.new('RGB',(w,h),'#f7f0dc'),dtype=float);inside=Image.fromarray(np.uint8(np.clip(inner+(grain*.55)[:,:,None],0,255)));im.paste(inside,mask=mask)
 return uri(im)

def brush(d,number):
 pts=d['points'];xs,ys=zip(*pts);x,y=int(min(xs)-5),int(min(ys)-5);w,h=int(max(xs)-x+6),int(max(ys)-y+6)
 rng=np.random.default_rng(seed(str(pts)+str(number)));scale=3;im=Image.new('RGBA',(w*scale,h*scale));dr=ImageDraw.Draw(im)
 for k in range(len(pts)-1):
  a,b=pts[k:k+2];steps=max(3,int(np.hypot(b[0]-a[0],b[1]-a[1])/3));line=[]
  for t in np.linspace(0,1,steps):line.append(((a[0]*(1-t)+b[0]*t-x+float(rng.normal(0,.35)))*scale,(a[1]*(1-t)+b[1]*t-y+float(rng.normal(0,.35)))*scale))
  dr.line(line,fill=(*ImageColor.getrgb(d['color']),int(rng.integers(185,245))),width=max(2,round(d['width']*scale*float(rng.uniform(.8,1.2)))))
 return {'box':[x,y,w,h],'url':uri(im.resize((w,h),Image.Resampling.LANCZOS))}

def decorate(layout):
 w,h=layout['width'],layout['height'];style=layout['style'];assets={'schema':3,'backgroundUrl':paper(style,layout['palette']['paper'],w,h),'shadowLayers':[{'radius':1.3,'dx':0,'dy':2,'opacity':.23},{'radius':9,'dx':2,'dy':7,'opacity':.14}], 'tapes':[], 'brushes':[]}
 for i,f in enumerate(layout['photos']):
  x,y,fw,fh=map(int,f['box']);pad=24;mask=decode(f['cutoutUrl']).getchannel('A') if f.get('cutoutUrl') else Image.new('L',(fw,fh),255)
  shadow=Image.new('RGBA',(fw+2*pad,fh+2*pad))
  for spec in assets['shadowLayers']:
   a=Image.new('L',shadow.size);a.paste(mask,(pad+spec['dx'],pad+spec['dy']));a=a.filter(ImageFilter.GaussianBlur(spec['radius'])).point(lambda v:int(v*spec['opacity']));layer=Image.new('RGBA',shadow.size,'#29241e');layer.putalpha(a);shadow.alpha_composite(layer)
  f['physicalShadow']={'box':[x-pad,y-pad,fw+2*pad,fh+2*pad],'url':uri(shadow)}
  f['edgeHighlight']=not bool(f.get('cutoutUrl'))
 for i,t in enumerate(layout['stickers']):
  x,y,bw,bh=map(int,t['box']);rng=np.random.default_rng(seed(str(t)+style));a=Image.new('RGBA',(bw*3,bh*3));dr=ImageDraw.Draw(a);points=[(j, int(rng.integers(0,5))) for j in range(0,bw*3,3)]+[(j,bh*3-1-int(rng.integers(0,5))) for j in reversed(range(0,bw*3,3))];dr.polygon(points,fill=(*ImageColor.getrgb(t['color']),105))
  for k in range(bw*2):
   xx,yy=int(rng.integers(0,bw*3)),int(rng.integers(0,bh*3));dr.line((xx,yy,xx+3,yy+1),fill=(255,255,255,55),width=1)
  assets['tapes'].append({'box':[x,y,bw,bh],'url':uri(a.resize((bw,bh),Image.Resampling.LANCZOS)),'blend':'multiply'})
 assets['brushes']=[brush(d,i) for i,d in enumerate(layout.get('doodles',[]))];layout['material']=assets;return layout

def place(img,asset,rotation=0,pivot=None,multiply=False):
 layer=Image.new('RGBA',img.size);src=decode(asset['url']);x,y,w,h=asset['box'];src=src.resize((int(w),int(h)),Image.Resampling.LANCZOS);layer.paste(src,(int(x),int(y)))
 if rotation:layer=layer.rotate(-rotation,resample=Image.Resampling.BICUBIC,center=pivot)
 if multiply:
  rgb=ImageChops.multiply(img.convert('RGB'),layer.convert('RGB'));img.paste(rgb,mask=layer.getchannel('A'))
 else:img.paste(layer,(0,0),layer)
