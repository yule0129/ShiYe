"""Joint photo/type slicing-floorplan search using real reference anchors.

Leaves are sized from source aspects, protected regions and measured type. This
is an adaptive BSP search, not an indexed photo template or a score override.
"""
import math,copy,collections,hashlib,json
_PLAN_CACHE=collections.OrderedDict()
import numpy as np
from backend.models.plog_page_geometry import text_bounds
from backend.models.plog_retrieval import assigned_anchors

def pack(photos,roles,texts,palette,style,variant,rng):
 from backend.models.parametric_plog_engine import text_block
 hero=int(roles.get('hero',0));cuts=roles.get('_cutouts',{});anchors=assigned_anchors(roles['_prototype'],photos,hero) if roles.get('_prototype') else {}
 diagnostics=collections.Counter();examples=[]
 def fail(reason,**data):
  diagnostics[reason]+=1
  if len(examples)<5:examples.append(dict(reason=reason,**data))
  return None
 notes=[t for t in texts if t['kind']=='note'];items=[];area=720*960
 photo_total=(.58 if roles.get('_density')=='airy' else .90)*area;text_total=sum(t['box'][2]*t['box'][3] for t in notes)*1.17
 ratios=[(cuts[i][1][2]-cuts[i][1][0])/(cuts[i][1][3]-cuts[i][1][1]) if i in cuts else p.ratio for i,p in enumerate(photos)]
 strengths=[(2.65 if i==hero else 1.)*min(2.4,max(.45,ratios[i])) for i in range(len(photos))]
 for i,p in enumerate(photos):
  ratio=p.ratio;crop=None
  if i in cuts:
   r,b=cuts[i];aw,ah=r['alphaMask'].size;crop=(b[0]/aw,b[1]/ah,(b[2]-b[0])/aw,(b[3]-b[1])/ah);ratio=(b[2]-b[0])/(b[3]-b[1])
  x,y=anchors.get(i,(100+500*(i%2),180+600*i/max(1,len(photos)-1)))
  items.append({'kind':'photo','index':i,'ratio':ratio,'weight':photo_total*strengths[i]/sum(strengths),'anchor':(x,y),'crop':crop})
 for i,t in enumerate(notes):items.append({'kind':'text','index':i,'ratio':t['box'][2]/t['box'][3],'weight':t['box'][2]*t['box'][3]*1.50,'anchor':(t['box'][0]+75,t['box'][1]+t['box'][3]/2)})
 def divide(group,box,random):
  if len(group)==1:return [(group[0],box)]
  x,y,w,h=box;options=[]
  for axis in (0,1):
   ordered=sorted(group,key=lambda q:q['anchor'][axis]+random.uniform(-75,75));total=sum(q['weight'] for q in ordered);prefix=0
   for k in range(1,len(group)):
    prefix+=ordered[k-1]['weight'];fraction=prefix/total
    if len(group)>3 and not .15<fraction<.85:continue
    a=(x,y,w*fraction,h) if axis==0 else (x,y,w,h*fraction);b=(x+w*fraction,y,w*(1-fraction),h) if axis==0 else (x,y+h*fraction,w,h*(1-fraction))
    cost=.22*abs(fraction-.5)
    for members,rect in ((ordered[:k],a),(ordered[k:],b)):
     aspect=rect[2]/max(1,rect[3]);ideal=members[0]['ratio'] if len(members)==1 else sum(q['ratio'] for q in members)/len(members)
     cost+=(math.log(aspect/ideal)**2 if len(members)==1 else max(0,abs(math.log(aspect/ideal))-.8)**2)
     if len(members)==1 and members[0]['kind']=='text':
      note=notes[members[0]['index']];tw=min(250,rect[2]-11)
      if tw<77:cost+=100
      else:
       fitted=text_block(note['text'],(0,0,int(tw),0),13,'note',style,palette,note['field'],maximum=100,padding=note['padding'])
       if fitted['box'][3]>rect[3]-12:cost+=100+fitted['box'][3]/max(1,rect[3])
      if rect[2]>265:cost+=3
    options.append((cost,ordered[:k],ordered[k:],a,b))
  if not options:
   ordered=sorted(group,key=lambda q:q['anchor'][0]);k=max(1,len(group)//2);fraction=sum(q['weight'] for q in ordered[:k])/sum(q['weight'] for q in ordered);a=(x,y,w*fraction,h);b=(x+w*fraction,y,w*(1-fraction),h);return divide(ordered[:k],a,random)+divide(ordered[k:],b,random)
  options.sort(key=lambda q:q[0]);choice=options[0] if random.random()<.55 else options[random.randrange(min(4,len(options)))];_,left,right,a,b=choice
  return divide(left,a,random)+divide(right,b,random)
 def realize(leaves,random,partial=False):
  frames=[];new_notes={};loss=0.;opaque=0.
  for item,(x,y,w,h) in leaves:
   margin=3 if item['kind']=='text' else 1
   x+=margin;y+=margin;w-=margin*2;h-=margin*2
   if min(w,h)<38:return fail('small_leaf',w=w,h=h)
   if item['kind']=='text':
    old=notes[item['index']];width=min(250,w-5)
    if width<(68 if roles.get('_density')=='rich' else 77):return fail('narrow_text',w=w,h=h)
    t=text_block(old['text'],(0,0,int(width),0),old['size'],'note',style,palette,old['field'],maximum=100,padding=old['padding'])
    if t['box'][3]>h-5:t=text_block(old['text'],(0,0,int(width),0),13,'note',style,palette,old['field'],maximum=100,padding=old['padding'])
    if t['box'][3]>h-5:return fail('text_height',w=w,h=h,textHeight=t['box'][3],chars=len(old['text']))
    tw,th=t['box'][2:];xx=x+(w-tw)/2;yy=y+(h-th)/2
    t.update(bare=True,fill=old['fill'],ink=old['ink'],box=(xx,yy,tw,th),rotation=old.get('rotation',0)*.55)
    tb=text_bounds(t)
    if tb[0]<x-1 or tb[1]<y-1 or tb[0]+tb[2]>x+w+1 or tb[1]+tb[3]>y+h+1:return fail('rotated_text',box=t['box'],leaf=[x,y,w,h])
    new_notes[item['index']]=t;loss+=.08*(1-tw*th/(w*h));continue
   i=item['index'];p=photos[i];crop=item['crop']
   sign = 1 if (i+variant)%2 else -1
   if style=='editorial_magazine':
    theta = (1.5 if i==hero else sign*(4.2+(i%3)*1.1))
   elif style=='film_polaroid':
    theta = sign*(4.8+(i%3)*1.4)
   else:
    theta = sign*(6.2+(i%3)*1.8)
   if roles.get('_density')=='rich':theta*=.82
   c,s=abs(math.cos(math.radians(theta))),abs(math.sin(math.radians(theta)));shrink=min(w/(w*c+h*s),h/(h*c+w*s));fw=max(25,round(w*shrink));fh=max(25,round(h*shrink));foot=21 if not crop and i==len(photos)-1 else 0;edge=3 if foot else 0
   iw,ih=fw-2*edge,fh-edge-foot
   if min(iw,ih)<22:return fail('small_photo')
   cx,cy=x+w/2,y+h/2;fx,fy=round(cx-fw/2),round(cy-fh/2);image=None
   if crop:
    iw=min(max(20,iw-10),max(20,ih-10)*item['ratio']);ih=iw/item['ratio'];fw,fh=round(iw)+10,round(ih)+10;fx,fy=round(cx-fw/2),round(cy-fh/2);iw,ih=fw-10,fh-10
    sx,sy,sw,sh=crop;image=(fx+5-sx*iw/sw,fy+5-sy*ih/sh,iw/sw,ih/sh)
    r,b=cuts[i];mask=np.asarray(r['alphaMask'].crop(b));occupancy=float((mask>128).mean());opaque+=iw*ih*occupancy
   else:
    fullw=max(iw,ih*p.ratio);fullh=fullw/p.ratio
    faces=p.faces;lo_x=max(iw-fullw,-min(a for a,b,c,d in faces)*fullw);hi_x=min(0,iw-max(a+c for a,b,c,d in faces)*fullw);lo_y=max(ih-fullh,-min(b for a,b,c,d in faces)*fullh);hi_y=min(0,ih-max(b+d for a,b,c,d in faces)*fullh)
    lo_x,hi_x,lo_y,hi_y=math.ceil(lo_x),math.floor(hi_x),math.ceil(lo_y),math.floor(hi_y)
    if lo_x<=hi_x and lo_y<=hi_y and iw*ih/(fullw*fullh)>=.45:
     ox=float(np.clip((iw-fullw)/2,lo_x,hi_x));oy=float(np.clip((ih-fullh)/2,lo_y,hi_y));image=(fx+edge+round(ox),fy+edge+round(oy),round(fullw),round(fullh));loss+=.16*(1-iw*ih/(fullw*fullh))
    else:
     nw=min(iw,ih*p.ratio);nh=nw/p.ratio;fw,fh=round(nw)+2*edge,round(nh)+edge+foot;fx,fy=round(cx-fw/2),round(cy-fh/2);iw,ih=fw-2*edge,fh-edge-foot;image=(fx+edge,fy+edge,iw,ih);loss+=.45*(1-fw*fh/max(1,w*h))
    opaque+=iw*ih
   f=dict(id=p.id,index=i,role='hero' if i==hero else roles.get('roles',['support']*len(photos))[i],box=(fx,fy,fw,fh),image=image,row=i,edge=edge,foot=foot,rotation=theta,shape='rect',radius=0,label='',labelPoint=(fx+edge+4,fy+fh-foot+2),labelSize=12,labelInk='#24231e',fill=palette['frame'],memberColor=p.member_color or palette['accent'],labelLineArea=0,labelInkArea=0,skeleton='reference_joint_bsp',polaroid=bool(foot))
   if crop:f['sourceCrop']=crop
   frames.append(f)
  frames.sort(key=lambda f:(f['index']!=hero,f['index']));rate=opaque/area
  if not partial:loss+=12*abs(rate-.62)+20*max(0,.58-rate)
  return loss,rate,frames,new_notes
 state=rng.getstate();best=None
 # Exact subset row partition of measured leaves. The guillotine strips have
 # unequal, source-adaptive widths; sorting by reference anchors preserves the
 # retrieved spatial story. No grid coordinates or image-index slots are used.
 from functools import lru_cache
 from itertools import combinations
 n=len(items);total=sum(q['weight'] for q in items);page_height=842
 usable=700*page_height
 leaf_areas=[q['weight']/total*usable for q in items]
 @lru_cache(maxsize=None)
 def row(mask):
  indices=[i for i in range(n) if mask>>i&1];height=sum(leaf_areas[i] for i in indices)/700
  if height<40 or (len(photos)>=5 and not any(items[i]['kind']=='photo' for i in indices)):return None
  xx=10;leaves=[]
  for i in sorted(indices,key=lambda i:items[i]['anchor'][0]):
   width=leaf_areas[i]/height;leaves.append((items[i],(xx,106,width,height)));xx+=width
  value=realize(leaves,rng,True)
  if value is None:return None
  desired=sum(leaf_areas[i] for i in indices if items[i]['kind']=='photo')
  cost=value[0]+40*max(0,desired-value[1]*area)/area
  return cost,indices,height
 @lru_cache(maxsize=None)
 def solve(mask):
  if not mask:return 0.,()
  first=(mask&-mask).bit_length()-1;others=[i for i in range(first+1,n) if mask>>i&1];winner=(float('inf'),())
  for count in range(min(3,len(others))+1):
   for subset in combinations(others,count):
    take=(1<<first)+sum(1<<i for i in subset);r=row(take)
    if r is None:continue
    rest,plan=solve(mask^take);cost=r[0]+rest
    if cost<winner[0]:winner=(cost,(take,)+plan)
  return winner
 key=hashlib.sha256(repr((('editorial' if style=='editorial_magazine' else 'film' if style=='film_polaroid' else 'normal'),variant if style=='film_polaroid' else 0,roles.get('_density'),hero,[(p.id,p.ratio,p.faces) for p in photos],[(t['text'],t['size'],t['box'][2:]) for t in notes],[(i,b,hashlib.sha256(r['alphaMask'].tobytes()).hexdigest()) for i,(r,b) in cuts.items()],[(q['kind'],q['index'],q['anchor']) for q in items])).encode()).hexdigest()
 if key in _PLAN_CACHE:cost,plan=_PLAN_CACHE[key]
 else:
  cost,plan=solve((1<<n)-1);_PLAN_CACHE[key]=(cost,plan)
  if len(_PLAN_CACHE)>48:_PLAN_CACHE.popitem(last=False)
 if plan:
  yy=106;leaves=[]
  ordered=sorted(plan,key=lambda mask:sum(items[i]['anchor'][1] for i in row(mask)[1])/len(row(mask)[1]))
  for mask in ordered:
   _,indices,height=row(mask);xx=10
   for i in sorted(indices,key=lambda i:items[i]['anchor'][0]):
    width=leaf_areas[i]/height;leaves.append((items[i],(xx,yy,width,height)));xx+=width
   yy+=height
  best=realize(leaves,rng)
 if best is None:
  for attempt in range(40):
   leaves=divide(items,(10,106,700,page_height),rng);result=realize(leaves,rng)
   if result and (best is None or result[0]<best[0]):best=result
 roles['_bsp_diagnostics']={'failures':dict(diagnostics),'examples':examples,'found':best is not None,'rowStates':solve.cache_info().currsize,'measuredRowOptions':row.cache_info().currsize}
 if best is None:
  rng.setstate(state);return None
 _,rate,frames,new_notes=best
 index=0
 for k,t in enumerate(texts):
  if t['kind']=='note':texts[k]=new_notes[index];index+=1
 return frames
