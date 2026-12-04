"""Observable, same-source degradations. No assigned scores or fake preferences."""
import base64,copy,io,math
from PIL import Image

HARD_KINDS=('longcopy','lowphoto','flat','no_white_edge','unbalanced','no_hierarchy')

def move_frame(f,scale=1.,dx=0,dy=0):
    x,y,w,h=f['box'];cx,cy=x+w/2,y+h/2
    def box(b):return tuple(round(v) for v in (cx+(b[0]-cx)*scale+dx,cy+(b[1]-cy)*scale+dy,b[2]*scale,b[3]*scale))
    for key in ('box','image','cutoutBox','labelBox'):
        if key in f:f[key]=box(f[key])
    lx,ly=f['labelPoint'];f['labelPoint']=(round(cx+(lx-cx)*scale+dx),round(cy+(ly-cy)*scale+dy))
    f['labelSize']=max(9,round(f['labelSize']*scale))
    if f.get('whiteBorderPixels'):f['whiteBorderPixels']*=scale

def degrade(layout,photos,kind):
    from backend.models.parametric_plog_engine import text_block,glyph_metrics
    from backend.models.photo_analyzer import foreground_sticker
    from backend.models.plog_page_geometry import routed_link
    from backend.models.plog_aesthetic_scorer import bounds
    result=copy.deepcopy(layout);result['negative']=kind;result['id']+='-'+kind
    if kind in ('longcopy','no_hierarchy'):
        for i,t in enumerate(result['texts']):
            if (kind=='longcopy' and t['kind']=='note') or (kind=='no_hierarchy' and t['kind']=='title'):
                value=(t['text']+'今天拍下的每个角度都想留着，等以后再翻到这里的时候，应该还会记起一起走过的小路。') if kind=='longcopy' else t['text']
                block=text_block(value,t['box'],11 if kind=='longcopy' else 18,t['kind'],result['style'],result['palette'],t['field'],maximum=8)
                block.update(bare=True,fill=t['fill'],ink=t['ink']);result['texts'][i]=block
    elif kind in ('lowphoto','flat','unbalanced'):
        for f in result['photos']:
            if kind=='lowphoto':move_frame(f,.65)
            elif kind=='flat':
                f['rotation']=0
                if f['role']=='hero':move_frame(f,.67)
            elif f['role']=='hero':move_frame(f,1.,dx=-min(42,max(0,f['box'][0]-18)),dy=0)
            if f['label']:_,f['labelLineArea'],f['labelInkArea']=glyph_metrics(f['label'],f['labelSize'],True,False)
    elif kind=='no_white_edge':
        for f in result['photos']:
            if not f.get('cutoutUrl'):continue
            foreground=foreground_sticker(photos[f['index']]);bbox=foreground['alphaMask'].getbbox();w,h=f['box'][2:]
            a=foreground['alphaMask'].crop(bbox).resize((w-10,h-10),Image.Resampling.LANCZOS)
            subject=photos[f['index']].image.convert('RGBA').resize(foreground['alphaMask'].size).crop(bbox).resize((w-10,h-10));subject.putalpha(a)
            image=Image.new('RGBA',(w,h));image.alpha_composite(subject,(5,5));stream=io.BytesIO();image.save(stream,format='PNG')
            f.update(cutoutUrl='data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode(),whiteBorderPixels=0)
    # All visible link endpoints follow the transformed photos.
    obstacles=[bounds(f) for f in result['photos']]+[t['box'] for t in result['texts']];links=[]
    for link in result['links']:
        a=next(f for f in result['photos'] if f['id']==link['fromId']);b=next(f for f in result['photos'] if f['id']==link['toId'])
        route=routed_link(a,b,obstacles,result['width'],result['height'])
        if route:link['path'],link['points'],link['box']=route;links.append(link)
    result['links']=links
    return result
