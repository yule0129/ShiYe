"""Five distinct, face-safe photographic skeletons around short caption pockets."""
import math
import numpy as np
from backend.models.plog_aesthetic_scorer import area,bounds,guard_boxes,intersection,union_area,contrast

SKELETONS={'denim_cloud':'hero_upper_left_fan','kraft_torn':'diagonal_paper_stack','editorial_magazine':'asymmetric_editorial','film_polaroid':'film_time_strips','dopamine_collage':'radial_diecut_cluster'}
from backend.models.plog_page_geometry import text_bounds
from collections import OrderedDict
_opacity_cache=OrderedDict()

def sticker_opacity(result,bbox,w,h):
    from PIL import Image,ImageFilter,ImageChops
    import hashlib
    if '_opacity_sha' not in result:result['_opacity_sha']=hashlib.sha256(result['alphaMask'].tobytes()).hexdigest()
    key=(result['_opacity_sha'],tuple(bbox),w,h)
    if key not in _opacity_cache:
        alpha=result['alphaMask'].crop(bbox).resize((max(1,w-10),max(1,h-10)),Image.Resampling.LANCZOS)
        padded=Image.new('L',(w,h));padded.paste(alpha,(5,5))
        outline=padded.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(.35))
        _opacity_cache[key]=ImageChops.screen(outline,padded).resize((max(1,round(w/4)),max(1,round(h/4))),Image.Resampling.BILINEAR)
        if len(_opacity_cache)>256:_opacity_cache.popitem(last=False)
    _opacity_cache.move_to_end(key)
    return _opacity_cache[key]

def anchor(style,pos,count,variant):
    t=pos/max(1,count-1);phase=pos*math.pi*(3-math.sqrt(5))+variant*.3
    if style=='denim_cloud':
        if pos==0:return 270,320
        return 365+175*math.cos(phase),520+235*math.sin(phase)
    if style=='kraft_torn':
        return (280 if pos==0 else 200+320*t,255+520*t)
    if style=='editorial_magazine':
        if pos==0:return 465,365
        return (220+310*(pos%2),630+170*((pos-1)/max(1,count-2)))
    if style=='film_polaroid':
        if count<=3:return ((280,310),(490,540),(280,710))[pos]
        cols=2 if count<=4 else 3;rows=math.ceil(count/cols)
        return 80+(pos%cols+.5)*560/cols,230+(pos//cols+.5)*560/rows+(32 if pos%cols else 0)
    if count<=3:return ((350,510),(350,190),(565,710))[pos]
    if pos==0:return 350,400
    return 360+210*math.cos(phase),470+280*math.sin(phase)

def _pack_once(photos,roles,texts,palette,family,style,rng,variant):
    role_list=roles.get('roles',[]);hero=role_list.index('hero') if 'hero' in role_list else int(roles.get('hero',0));hero=min(max(hero,0),len(photos)-1)
    order=[hero]+sorted([i for i in range(len(photos)) if i!=hero],key=lambda i:(-len(photos[i].faces) if photos[i].face_source=='detector' else 0,i in roles.get('_cutouts',{}),-photos[i].ratio));frames=[];obstacles=[text_bounds(t) for t in texts];cutouts=roles.get('_cutouts',{})
    cx,cy=np.meshgrid(np.arange(70,667,12),np.arange(100,901,12));cx=cx.ravel();cy=cy.ravel()
    def overlap(x,y,w,h,box):
        a,b,bw,bh=box
        return np.maximum(0,np.minimum(x+w,a+bw)-np.maximum(x,a))*np.maximum(0,np.minimum(y+h,b+bh)-np.maximum(y,b))
    from backend.models.plog_retrieval import assigned_anchors
    anchors=assigned_anchors(roles['_prototype'],photos,hero) if roles.get('_prototype') else {}
    for pos,index in enumerate(order):
        p=photos[index];role=role_list[index] if len(role_list)>index else ('hero' if index==hero else 'detail' if index==roles.get('detail') else 'bts' if any(e['kind']=='bts' and index in (e['from'],e['to']) for e in roles.get('links',[])) else 'support')
        tx,ty=anchors.get(index,anchor(style,pos,len(photos),variant));tx+=rng.uniform(-16,16);ty+=rng.uniform(-20,20)
        crop=None;ratio=p.ratio
        if index in cutouts:
            result,bbox=cutouts[index];aw,ah=result['alphaMask'].size
            crop=(bbox[0]/aw,bbox[1]/ah,(bbox[2]-bbox[0])/aw,(bbox[3]-bbox[1])/ah);ratio=(bbox[2]-bbox[0])/(bbox[3]-bbox[1])
        base=(475 if pos==0 and len(photos)<=3 else 435 if pos==0 else 420 if len(photos)<=3 else 305 if len(photos)<6 else 280)
        maxh=(650 if style=='editorial_magazine' and pos==0 else 620 if pos==0 else 425 if len(photos)<=3 else 340 if len(photos)<6 else 280)
        if style=='film_polaroid':base=470 if len(photos)<=3 else 375 if pos==0 else 330 if len(photos)<=6 else 270;maxh=430 if len(photos)<=3 else 360 if len(photos)<=6 else 300
        if style=='dopamine_collage' and crop:base*=1.08;maxh*=1.08
        base*=roles.get('_packing_scale',1.)*(1+(variant-1)*.04);maxh*=roles.get('_packing_scale',1.)
        if pos>0:base*=roles.get('_secondary_scale',1.);maxh*=roles.get('_secondary_scale',1.)
        bw=min(base,maxh*ratio);bh=bw/ratio;guards=[g for f in frames for g in guard_boxes(f,photos[f['index']])]
        free=[];covered=0.
        if frames:
            hb=bounds(frames[0]);free=[hb]
            for previous in frames[1:]:
                remaining=[]
                for cell in free:
                    ox,oy,ow,oh=intersection(cell,bounds(previous));x,y,w,h=cell
                    if not ow*oh:remaining.append(cell);continue
                    parts=((x,y,w,oy-y),(x,oy+oh,w,y+h-oy-oh),(x,oy,ox-x,oh),(ox+ow,oy,x+w-ox-ow,oh))
                    remaining.extend(q for q in parts if area(q)>0)
                free=remaining
            covered=area(hb)-sum(area(c) for c in free)
        selected=None
        for scale in (1.,.94,.86,.78,.68,.58,.48,.4,.32):
            polaroid=not crop and (pos==len(photos)-1 or style=='kraft_torn')
            edge=3 if polaroid else 2 if style=='film_polaroid' and not crop else 0
            foot=24 if polaroid else 16 if style=='film_polaroid' and not crop else 0
            iw,ih=max(30,round(bw*scale)),max(30,round(bh*scale));fw,fh=iw+edge*2,ih+edge+foot
            if crop:fw,fh=iw+10,ih+10
            theta=(1 if (pos+variant)%2 else -1)*rng.uniform(3,6)
            if len(photos)<=3 and pos==0:theta=math.copysign(rng.uniform(3,4),theta)
            if style=='editorial_magazine':theta=0 if pos==0 else rng.uniform(-1.5,1.5)
            if style=='film_polaroid':theta=(variant-1)*.7
            image=(edge,edge,iw,ih)
            if crop:
                sx,sy,sw,sh=crop;image=(5-sx*iw/sw,5-sy*ih/sh,iw/sw,ih/sh)
            f=dict(id=p.id,index=index,role=role,box=(0,0,fw,fh),image=image,row=pos,edge=edge,foot=foot,rotation=theta,shape='rect',radius=0,
                   polaroid=polaroid,label='',labelPoint=(edge+4,fh-foot+2),labelSize=12,labelInk='#24231e' if contrast('#24231e',palette['frame'])>=4.5 else '#fffdf7',
                   fill=palette['frame'],memberColor=p.member_color or palette['accent'],labelLineArea=0,labelInkArea=0,skeleton=SKELETONS[style])
            if crop:f['sourceCrop']=crop
            x=np.rint(cx-fw/2);y=np.rint(cy-fh/2);bx,by,bwidth,bheight=bounds(f);xx=x+bx;yy=y+by
            valid=(xx>=16)&(yy>=105)&(xx+bwidth<=704)&(yy+bheight<=930)
            for o in obstacles+guards:valid &= overlap(xx-.05,yy-.05,bwidth+.1,bheight+.1,o)==0
            for gx,gy,gw,gh in guard_boxes(f,p):
                for o in obstacles:valid &= overlap(x+gx-.05,y+gy-.05,gw+.1,gh+.1,o)==0
            nearest=np.zeros(len(x))
            for previous in frames:
                b=bounds(previous);r=overlap(xx,yy,bwidth,bheight,b)/max(1,min(bwidth*bheight,area(b)))
                valid &= r<=.29;nearest=np.maximum(nearest,r)
            if frames:
                added=np.zeros(len(x))
                for cell in free:added+=overlap(xx,yy,bwidth,bheight,cell)
                valid &= (covered+added)/area(frames[0]['box'])<=.27
            ids=np.flatnonzero(valid)
            if not len(ids):continue
            merit=((cx-tx)**2+(cy-ty)**2)/400000+.55*np.abs(nearest-.15)+(1-scale)*1.6
            k=ids[np.argmin(merit[ids])];fx,fy=int(x[k]),int(y[k]);f['box']=(fx,fy,fw,fh)
            ix,iy,iw,ih=f['image'];f['image']=(fx+ix,fy+iy,iw,ih);f['labelPoint']=(fx+edge+4,fy+fh-foot+2)
            selected=f;break
        if selected is None:raise ValueError(f'No face-safe placement for {style}, photo {pos}')
        frames.append(selected)
    return frames

def _opaque_center_coverage(frames,roles):
    from PIL import Image,ImageDraw,ImageChops,ImageFilter
    canvas=Image.new('L',(180,240));cutouts=roles.get('_cutouts',{})
    for f in frames:
        layer=Image.new('L',canvas.size);x,y,w,h=f['box']
        if f['index'] in cutouts:
            result,bbox=cutouts[f['index']]
            mask=sticker_opacity(result,bbox,w,h)
            layer.paste(mask,(round(x/4),round(y/4)))
        else:
            ix,iy,iw,ih=intersection(f['image'],f['box']);ImageDraw.Draw(layer).rectangle((ix/4,iy/4,(ix+iw)/4,(iy+ih)/4),fill=255)
        layer=layer.rotate(-f['rotation'],center=((x+w/2)/4,(y+h/2)/4),resample=Image.Resampling.BILINEAR)
        canvas=ImageChops.lighter(canvas,layer)
    return float((np.asarray(canvas)>128).mean()) if roles.get('_page_version',0)>=9 else float((np.asarray(canvas)[29:216,9:171]>128).mean())

def pack_photos(photos,roles,texts,palette,family,style,rng,variant):
    if roles.get('_page_version',0)>=9:
        from backend.models.plog_joint_bsp import pack
        joint=pack(photos,roles,texts,palette,style,variant,rng)
        if joint is not None:return densify(joint,photos,roles,texts)
    state=rng.getstate();last=None;plans=[]
    for scale in (1.8,1.65,1.5,1.4,1.3,1.18,1.06,1.,.90,.78,.68):
        for secondary in ((1.,.78,.56,.4) if len(photos)<=6 else (1.,)):
            rng.setstate(state)
            try:
                frames=_pack_once(photos,{**roles,'_packing_scale':scale,'_secondary_scale':secondary},texts,palette,family,style,rng,variant)
                coverage=_opaque_center_coverage(frames,roles)
                hero=next(f for f in frames if f['role']=='hero')
                priority=abs(coverage-.62)+(.3 if style=='editorial_magazine' and hero['box'][2]<396 else 0)
                plans.append((priority,frames))
                break
            except ValueError as error:last=error
        if plans and .58<=coverage<=.66:break
    if plans:
        frames=min(plans,key=lambda p:p[0])[1]
        return densify(frames,photos,roles,texts)
    raise last


def growth_frame(old,photo,dx,dy,mode):
    import copy
    f=copy.deepcopy(old);x,y,w,h=f['box'];cx,cy=x+w/2,y+h/2;edge=f['edge'];foot=f['foot']
    if f.get('sourceCrop'):
        if mode!='scale':return None
        iw,ih=round((w-10)*1.04),round((h-10)*1.04);fw,fh=iw+10,ih+10
    else:
        iw=round((w-2*edge)*(1.04 if mode in ('scale','widen') else 1))
        ih=round((h-edge-foot)*(1.04 if mode in ('scale','heighten') else 1))
        fw,fh=iw+2*edge,ih+edge+foot
    fx,fy=round(cx-fw/2+dx),round(cy-fh/2+dy);f['box']=(fx,fy,fw,fh)
    if f.get('sourceCrop'):
        sx,sy,sw,sh=f['sourceCrop'];f['image']=(fx+5-sx*iw/sw,fy+5-sy*ih/sh,iw/sw,ih/sh)
    else:
        fullw=max(iw,round(ih*photo.ratio));fullh=max(ih,round(iw/photo.ratio))
        if iw*ih/(fullw*fullh)<.70:return None
        faces=photo.faces;fcx=(min(b[0] for b in faces)+max(b[0]+b[2] for b in faces))/2
        fcy=(min(b[1] for b in faces)+max(b[1]+b[3] for b in faces))/2
        ox=round(np.clip(iw/2-fcx*fullw,iw-fullw,0));oy=round(np.clip(ih/2-fcy*fullh,ih-fullh,0))
        # Cover cropping is allowed only when every protected box remains whole.
        if any(ox+a*fullw<0 or oy+b*fullh<0 or ox+(a+c)*fullw>iw or oy+(b+d)*fullh>ih for a,b,c,d in faces):return None
        f['image']=(fx+edge+ox,fy+edge+oy,fullw,fullh)
        f['coverCrop']=fullw>iw or fullh>ih
    return f


def densify(frames,photos,roles,texts):
    """Grow actual photo content into free pockets, retaining all safety tests."""
    import copy
    coverage=_opaque_center_coverage(frames,roles)
    obstacles=[text_bounds(t) for t in texts]
    for _ in range(20):
        if coverage>=.595:break
        best=None
        for index,old in enumerate(frames):
            x,y,w,h=old['box'];cx,cy=x+w/2,y+h/2
            shifts=[(dx,dy) for dx in (-12,0,12) for dy in (-12,0,12)]+[(-18,0),(18,0),(0,-18),(0,18)]
            modes=('scale',) if old.get('sourceCrop') else ('scale','widen','heighten')
            for dx,dy,mode in [(dx,dy,mode) for dx,dy in shifts for mode in modes]:
                f=growth_frame(old,photos[old['index']],dx,dy,mode)
                if f is None:continue
                b=bounds(f)
                if b[0]<16 or b[1]<105 or b[0]+b[2]>704 or b[1]+b[3]>930:continue
                if any(area(intersection(b,o))>0 for o in obstacles):continue
                trial=frames.copy();trial[index]=f
                if any(area(intersection(bounds(later),g))>0 for i,earlier in enumerate(trial) for g in guard_boxes(earlier,photos[earlier['index']]) for later in trial[i+1:]):continue
                if any(area(intersection(o,g))>0 for g in guard_boxes(f,photos[f['index']]) for o in obstacles):continue
                if any(area(intersection(b,bounds(other)))/max(1,min(area(b),area(bounds(other))))>.29 for j,other in enumerate(frames) if j!=index):continue
                hb=bounds(trial[0])
                if union_area([intersection(hb,bounds(other)) for other in trial[1:]])/area(trial[0]['box'])>.27:continue
                rate=_opaque_center_coverage(trial,roles)
                if rate>.66 or rate<=coverage+.0005:continue
                if best is None or rate>best[0]:best=(rate,trial)
        if best is None:break
        coverage,frames=best
    return joint_repair(frames,photos,roles,texts) if coverage<.595 else frames


def admissible(frames,photos,texts):
    obstacles=[text_bounds(t) for t in texts];boxes=[bounds(f) for f in frames]
    if any(b[0]<16 or b[1]<105 or b[0]+b[2]>704 or b[1]+b[3]>930 for b in boxes):return False
    if any(area(intersection(b,o))>0 for b in boxes for o in obstacles):return False
    for i,f in enumerate(frames):
        for guard in guard_boxes(f,photos[f['index']]):
            if any(area(intersection(guard,o))>0 for o in obstacles+boxes[i+1:]):return False
        for b in boxes[i+1:]:
            if area(intersection(boxes[i],b))/max(1,min(area(boxes[i]),area(b)))>.29:return False
    return union_area([intersection(boxes[0],b) for b in boxes[1:]])/area(frames[0]['box'])<=.27


def joint_repair(frames,photos,roles,texts):
    """Backtrack a nearby secondary when greedy growth traps the main photo."""
    import copy
    from backend.models.plog_hard_negatives import move_frame
    coverage=_opaque_center_coverage(frames,roles)
    for _ in range(4):
        if coverage>=.595:break
        best=None
        for dx in (-12,0,12):
            for dy in (-12,0,12):
                for mode in ('scale','widen','heighten'):
                    hero=growth_frame(frames[0],photos[frames[0]['index']],dx,dy,mode)
                    if hero is None:continue
                    for index in range(1,len(frames)):
                        for sx,sy in ((-24,0),(24,0),(0,-24),(0,24),(-12,-12),(12,-12),(-12,12),(12,12)):
                            secondary=copy.deepcopy(frames[index]);move_frame(secondary,dx=sx,dy=sy)
                            trial=frames.copy();trial[0]=hero;trial[index]=secondary
                            if not admissible(trial,photos,texts):continue
                            rate=_opaque_center_coverage(trial,roles)
                            if coverage+.0005<rate<=.66 and (best is None or rate>best[0]):best=(rate,trial)
        if best is None:break
        coverage,frames=best
    return frames
