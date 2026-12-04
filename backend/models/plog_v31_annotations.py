"""Safe handwritten marginalia and loops, derived from actual photo corners."""
import math
from backend.models.plog_aesthetic_scorer import area,intersection,rotated_box,bounds
from backend.models.plog_page_geometry import text_bounds
from backend.models.plog_copy_v31 import ASIDES,POLICIES

def add_annotations(frames,texts,marks,doodles,groups,guards,story,style,palette,variant,block,safe_ink,photos=None):
 policy=POLICIES.get(story.get('density'),POLICIES['balanced'])
 append_stamps(texts,story,style,palette,block,guards)
 if story.get('density')=='rich':relocate_meta(frames,texts,guards,palette)
 used=[text_bounds(t) for t in texts]+[f['labelBox'] for f in frames if f.get('labelBox')];added=0
 for k in range(len(frames)*2):
  f=frames[k%len(frames)];x,y,w,h=f['box'];value=story.get('copyOverrides',{}).get(f'aside_{added}') or ASIDES[(k+variant)%len(ASIDES)];size=20 if story.get('density')=='airy' else 24
  from backend.models.parametric_plog_engine import glyph_metrics, safe_ink as _safe_ink
  family='cute' if style in ('denim_cloud','dopamine_collage') else 'longcang'
  width=min(190,math.ceil(glyph_metrics(value,size,False,False,family)[0])+14)
  t=block(value,(0,0,width,0),size,'aside',style,palette,f'aside_{added}',maximum=2);bw,bh=t['box'][2:]
  if bw*bh>w*h*.095:continue
  rot=(-1 if (k+variant)%2 else 1)*(6.0+(k%3)*1.8)
  paper_fill='#f7f0dc' if style=='kraft_torn' else palette['paper']
  bare_ink=palette['accent'] if (added%2==0 and style!='kraft_torn' and style!='editorial_magazine') else _safe_ink(palette['paperInk'],paper_fill)
  bare_ink=_safe_ink(bare_ink,paper_fill)
  t.update(bare=True,highlight=False,carrier='rule',fill=paper_fill,ink=bare_ink,rotation=rot)
  # Place in paper pockets just outside photo corners so unboxed handwritten art fonts stay sharp.
  spots=[(x-bw-6,y+6),(x+w+6,y+h-bh-6),(x+w+6,y+6),(x-bw-6,y+h-bh-6),(x+12,y-bh-6),(x+w-bw-12,y+h+6)]
  spot=next(((xx,yy) for xx,yy in spots if 8<=xx and yy>=104 and xx+bw<=712 and yy+bh<=943 and not any(area(intersection(rotated_box((xx,yy,bw,bh),{'box':(xx,yy,bw,bh),'rotation':t['rotation']}),o)) for o in guards+used+[bounds(fr) for fr in frames])),None)
  if spot is None:continue
  xx,yy=spot;t['box']=(xx,yy,bw,bh);texts.append(t);used.append(text_bounds(t));added+=1
  # A wave underline and an open curl, drawn as pressure-varied raster brush paths.
  points=[(xx+8+i*3,yy+bh+2+2*math.sin(i*.8)) for i in range(20)]
  box=(xx+5,yy+bh-2,68,10)
  if not any(area(intersection(box,g)) for g in guards):doodles.append({'points':points,'width':2,'color':palette['accent']})
  if added>=min(4,policy['asides']):break
 for n,f in enumerate(frames[:2]):
  x,y,w,h=f['box'];cx,cy=x+w-7,y+h-8
  pts=[(cx+14*math.sin(a),cy+10*math.sin(2*a)) for a in [j*.12 for j in range(63)]]
  box=(cx-18,cy-15,36,30)
  if 12<cx<700 and cy<932 and not any(area(intersection(box,o)) for o in guards+used):
   doodles.append({'points':pts,'width':2,'color':palette['paperInk']});groups.append({'motif':'curl','box':box,'mood':'warm'})



def append_stamps(texts,story,style,palette,block,guards):
 # Connected English handwriting, in real header pockets rather than fake lines.
 from backend.models.parametric_plog_engine import font,glyph_metrics
 stamp_count=2 if story.get('density')=='rich' else 0 if story.get('density')=='airy' else 1
 date=next((t for t in texts if t['kind']=='date'),None)
 xx=max(340,date['box'][0]+date['box'][2]+12 if date else 340)
 for j,value in enumerate(('our kind of day','just us') if stamp_count==2 else ('just like this',)):
  if j>=stamp_count:break
  field=f'script_note_{j}';value=story.get('copyOverrides',{}).get(field) or value
  size=32;family='handwriting' if any('\u4e00'<=c<='\u9fff' for c in value) else 'script'
  face=font(size,False,False,family);tw,th=face.getbbox(value,anchor='ls')[2],face.getbbox(value,anchor='ls')[3]-face.getbbox(value,anchor='ls')[1]
  while tw+4>min(272,710-xx) and size>14:
   size-=1;face=font(size,False,False,family);tw,th=face.getbbox(value,anchor='ls')[2],face.getbbox(value,anchor='ls')[3]-face.getbbox(value,anchor='ls')[1]
  if tw+4>min(272,710-xx):continue
  t=block(value,(xx,72,max(300,tw+16),0),size,'date',style,palette,field,maximum=1)
  t.update(lines=[value],lineArea=glyph_metrics(value,size,False,False,family)[1],inkArea=glyph_metrics(value,size,False,False,family)[2],baselines=[-face.getbbox(value,anchor='ls')[1]],kind='stamp',box=(xx,72,tw+4,th+4),padding=2,bare=True,fill=palette['paper'],ink=palette['paperInk'])
  if not any(area(intersection(text_bounds(t),g)) for g in guards):texts.append(t);xx+=tw+16


def relocate_meta(frames,texts,guards,palette):
 """Move rich-mode date/marginalia onto safe photographic corners, not faces."""
 from backend.models.parametric_plog_engine import font,glyph_metrics
 labels=[f['labelBox'] for f in frames if f.get('labelBox')]
 for t in [q for q in texts if q['kind'] in ('date','stamp')]:
  family=t.get('fontFamily');face=font(t['size'],t['heavy'],t['serif'],family);value=t['text'];width=math.ceil(face.getlength(value))+8;ink=face.getbbox(value,anchor='ls');height=ink[3]-ink[1]+8
  for f in sorted(frames,key=lambda f:-f['box'][2]*f['box'][3]):
   x,y,w,h=f['box']
   if width+12>w or width*height>w*h*.08:continue
   placed=False
   for xx,yy in ((x+w-width-6,y+h-height-6),(x+6,y+6),(x+w-width-6,y+6),(x+6,y+h-height-6)):
    trial={**t,'box':(xx,yy,width,height),'rotation':-.9};bounds_t=text_bounds(trial)
    occupied=[text_bounds(q) for q in texts if q is not t]+labels
    if any(area(intersection(bounds_t,b)) for b in guards+occupied):continue
    if bounds_t[0]<8 or bounds_t[1]<104 or bounds_t[0]+bounds_t[2]>712 or bounds_t[1]+bounds_t[3]>950:continue
    t.update(box=(xx,yy,width,height),padding=4,bare=False,highlight=True,carrier='rule',fill='#fff3ca',ink='#383125',rotation=-.9,placedOnPhoto=f['id'])
    placed=True;break
   if placed:break
