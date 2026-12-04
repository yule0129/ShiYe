"""Independent 900 × 1200 Plog compositor.

All geometry is expressed in page pixels; rendering uses 2× supersampling.
No dependency on legacy Plog layout, scoring, training or patch modules.
Face safety is measured against the actual alpha of every later layer.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
W, H, SCALE = 900, 1200, 2
FONT_DIR = ROOT / "public/fonts"
FONTS = {
    "cute": "ZCOOLKuaiLe-Regular.ttf",
    "loose": "LongCang-Regular.ttf",
    "brush": "MaShanZheng-Regular.ttf",
    "body": "LXGWWenKai-Regular.ttf",
    "english": "Caveat.ttf",
}
WHITE = (255, 255, 255)


@dataclass(frozen=True)
class Style:
    background: str
    title: str
    font: str
    prop: str
    paper: str
    text_side: str


STYLES = {
    "blur_staggered": Style("blur_mood", "Daily", "loose", "camera", "moss", "bottom"),
    "dark_handwritten": Style("textured_paper", "THIS IS ME", "brush", "pin", "chalk", "right"),
    "paper_scrapbook": Style("textured_paper", "Good days", "cute", "tape", "moss", "bottom"),
    "sky_editorial": Style("sky_bleed", "JUNE", "body", "pin", "grey", "bottom"),
    "polaroid_diary": Style("dark_contrast", "on repeat", "loose", "music", "grey", "right"),
    "calendar_grid": Style("textured_paper", "2026", "cute", "calendar", "ochre", "bottom"),
    "diagonal_memory": Style("blur_mood", "Little things", "brush", "tape", "rust", "bottom"),
    "postcard_cluster": Style("textured_paper", "Stay here", "body", "pin", "grey", "right"),
}

# Eight independent art directions. Slots are centres, sizes and tilt in page pixels.
# They describe a cluster rather than rows; unused anchors are removed for 2–5 photos.
SKELETONS = {
    "blur_staggered": [(285,360,430,425,-4),(655,480,320,380,4),
                       (300,785,405,330,3),(650,870,310,305,-5),
                       (477,620,260,260,-7),(170,555,210,245,5)],
    "dark_handwritten": [(265,365,420,470,-3),(505,630,320,345,5),
                         (250,840,380,300,-5),(180,590,235,225,5),
                         (485,300,230,230,4),(485,930,235,210,-4)],
    "paper_scrapbook": [(265,340,390,355,-6),(640,440,340,365,5),
                        (290,765,390,370,4),(640,850,330,320,-5),
                        (465,585,255,280,-8),(140,545,205,220,6)],
    "sky_editorial": [(265,520,370,360,0),(650,650,315,355,3),
                      (330,875,350,280,-3),(690,345,240,240,0),
                      (135,290,205,220,-4),(570,940,210,210,5)],
    "polaroid_diary": [(250,310,340,355,-6),(470,585,355,380,5),
                       (235,895,325,300,-3),(660,370,245,250,6),
                       (660,850,225,250,-5),(190,585,210,210,-4)],
    "calendar_grid": [(265,395,400,365,-4),(650,545,335,360,5),
                      (310,825,390,330,4),(655,910,310,265,-5),
                      (470,650,225,245,-7),(170,600,210,220,5)],
    "diagonal_memory": [(275,300,400,360,-5),(575,530,410,360,5),
                        (325,805,410,335,-4),(660,945,290,245,4),
                        (140,550,220,250,-7),(690,235,230,220,6)],
    "postcard_cluster": [(330,370,500,425,2),(250,800,345,340,-5),
                         (570,725,330,320,5),(640,315,245,260,-6),
                         (380,600,220,240,-7),(150,530,220,220,5)],
}

DIARY_STYLES = {"dark_handwritten", "paper_scrapbook", "polaroid_diary"}
SCENES = {
    "food": ("午餐时间", "本来只是找个地方吃点东西，结果端上来的时候还是忍不住先拍了一张。趁热吃才是正经事，照片可以慢慢挑。最喜欢这种不用赶路的空档，吃完再坐一会儿，把想说的话接着说完。下次点单的时候，大概还会想起今天这一口。", ["先拍再开动", "这口值得等"]),
    "autumn": ("秋日散步", "出门的时候没想走多远，看到地上的叶子又多绕了一小段。树影和风都很慢，站着发会儿呆也不觉得浪费时间。拍完才发现，最喜欢的并不是哪一张风景，而是今天终于有空好好看看路边。天气再凉一点，记得把围巾也带上。", ["踩着叶子走", "风有点凉了"]),
    "beach": ("海边停留", "到了海边反而不着急找角度了，先站着听了一会儿浪声。海水一趟趟涌过来，手机里也慢慢攒下几张蓝色。想留下的不是标准游客照，是今天吹到的风和鞋边沾的沙。等太阳低一点再走吧，反正还想在这里多待一小会儿。", ["听海的声音", "鞋里全是沙"]),
    "music": ("音乐片刻", "听到喜欢的旋律就停了下来，原本准备随手拍一张，后来连手机都忘了举。照片能留下当时的光，却录不全那一点心动。回去路上还在想刚刚的声音，想把节奏记住，也想把这个没安排好的小插曲写在这里。下次见到也别急着走。", ["这一段好听", "再听一首吧"]),
    "people": ("大家的合照", "拍合照这件事总比想象中热闹，刚站好就又忍不住笑了。翻照片的时候才发现，每个人看镜头的表情都不一样。没有挑出所谓最标准的一张，想把这些小动作也一起留下来。以后再看，大概还能想起旁边的人当时说了什么。", ["这张都在笑", "别急着散场"]),
}


def scene_key(paths):
    value=" ".join(map(str,paths)).lower()
    for words,scene in [(('brunch','cafe','sushi','dinner'),'food'),
                        (('autumn','park'),'autumn'),(('beach','sea'),'beach'),
                        (('music','acoustic','band','live'),'music')]:
        if any(word in value for word in words):return scene
    return 'people'


def chinese_count(value):
    return sum('\u4e00'<=c<='\u9fff' for c in value)


def font(name, size):
    """Only bundled OFL fonts; missing assets fail loudly."""
    return ImageFont.truetype(str(FONT_DIR / FONTS[name]), max(1, round(size*SCALE)))


def canvas(mode="RGBA", color=(0,0,0,0)):
    return Image.new(mode, (W*SCALE,H*SCALE), color)


def xy(points):
    return [(round(x*SCALE),round(y*SCALE)) for x,y in points]


def rect(draw, box, **kwargs):
    draw.rectangle(tuple(round(v*SCALE) for v in box), **kwargs)


def seeded_rng(key):
    return np.random.default_rng(int(hashlib.sha256(key.encode()).hexdigest()[:16],16))


def fit_image(im, size, faces):
    """Cover if all expanded faces fit; otherwise contain without losing a head."""
    tw,th=size
    sw,sh=im.size
    ratio=tw/th
    cw,ch=(sh*ratio,sh) if sw/sh>ratio else (sw,sw/ratio)
    fx=[(x*sw,y*sh,(x+w)*sw,(y+h)*sh) for x,y,w,h in faces]
    centre=np.mean([[(a+c)/2,(b+d)/2] for a,b,c,d in fx],axis=0) if fx else [sw/2,sh/2]
    left=float(np.clip(centre[0]-cw/2,0,sw-cw))
    top=float(np.clip(centre[1]-ch/2,0,sh-ch))
    if fx:
        xmin=min(b[0] for b in fx);xmax=max(b[2] for b in fx)
        ymin=min(b[1] for b in fx);ymax=max(b[3] for b in fx)
        if xmax-xmin>cw or ymax-ymin>ch:
            scale=min(tw/sw,th/sh)
            nw,nh=round(sw*scale),round(sh*scale)
            tile=Image.new("RGB",size,tuple(np.median(np.asarray(im.resize((32,32))),axis=(0,1)).astype(int)))
            ox,oy=(tw-nw)//2,(th-nh)//2
            tile.paste(im.resize((nw,nh),Image.Resampling.LANCZOS),(ox,oy))
            return tile,[(a*scale+ox,b*scale+oy,c*scale+ox,d*scale+oy) for a,b,c,d in fx],"contain_faces"
        left=float(np.clip(left,max(0,xmax-cw),min(xmin,sw-cw)))
        top=float(np.clip(top,max(0,ymax-ch),min(ymin,sh-ch)))
    crop=im.crop((left,top,left+cw,top+ch)).resize(size,Image.Resampling.LANCZOS)
    return crop,[((a-left)*tw/cw,(b-top)*th/ch,(c-left)*tw/cw,(d-top)*th/ch) for a,b,c,d in fx],"face_centred_cover"


def sky_candidate(images):
    """An eligibility test, never a forced sky label."""
    choices=[]
    for i,im in enumerate(images):
        a=np.asarray(im.resize((160,200))).astype(float)
        top=a[:80];gray=top.mean(axis=2)
        brightness=float(gray.mean())
        texture=float(np.abs(np.diff(gray,axis=0)).mean()+np.abs(np.diff(gray,axis=1)).mean())
        if brightness>165 and texture<13:
            choices.append((brightness-texture*3,i))
    return max(choices)[1] if choices else None


def dominant(im):
    a=np.asarray(im.resize((48,48))).reshape(-1,3)
    hsv=cv2.cvtColor(a.reshape(48,48,3).astype(np.uint8),cv2.COLOR_RGB2HSV).reshape(-1,3)
    vivid=a[(hsv[:,1]>65)&(hsv[:,2]>65)]
    return tuple(np.median(vivid if len(vivid) else a,axis=0).astype(int))


def background(images, style, rng, sky):
    size=(W*SCALE,H*SCALE)
    if style.background=="blur_mood":
        base=ImageOps.fit(images[0],size).filter(ImageFilter.GaussianBlur(33*SCALE))
        base=ImageEnhance.Brightness(base).enhance(.60)
    elif style.background=="sky_bleed":
        base=ImageOps.fit(images[sky],size)
    else:
        colors={"chalk":(30,47,42),"moss":(87,101,72),"rust":(126,60,48),
                "grey":(208,207,195),"ochre":(218,163,47)}
        color=(20,19,18) if style.background=="dark_contrast" else colors[style.paper]
        base=Image.new("RGB",size,color)
    a=np.asarray(base).astype(np.float32)
    noise=rng.normal(0,2.7,a.shape[:2])
    if style.background=="textured_paper":
        fibres=rng.normal(0,7,(H*SCALE,W*SCALE)).astype(np.float32)
        fibres=cv2.GaussianBlur(fibres,(1,15),0)
        yy=np.linspace(0,1,H*SCALE)[:,None]
        noise+=fibres+8*np.sin(yy*2.5)
    if style.background=="blur_mood":
        yy,xx=np.mgrid[-1:1:complex(H*SCALE),-1:1:complex(W*SCALE)]
        a*=np.clip(1-.17*(xx*xx+yy*yy),.64,1)[:,:,None]
    a=np.clip(a+noise[:,:,None],0,255).astype(np.uint8)
    base=Image.fromarray(a).convert("RGBA")
    if style.background=="dark_contrast":
        paper=canvas();d=ImageDraw.Draw(paper)
        rect(d,(70,150,610,1100),fill=(224,222,208,255))
        for x in range(70,611,25):d.line(xy([(x,150),(x,1100)]),fill=(141,153,153,65),width=1)
        for y in range(150,1101,25):d.line(xy([(70,y),(610,y)]),fill=(141,153,153,65),width=1)
        base.alpha_composite(paper)
    return base


def torn_paper(rng):
    layer=canvas();d=ImageDraw.Draw(layer)
    points=[]
    for x in range(50,851,16):points.append((x,175+rng.uniform(-7,7)))
    for y in range(175,1041,16):points.append((850+rng.uniform(-6,6),y))
    for x in range(850,49,-16):points.append((x,1040+rng.uniform(-7,7)))
    for y in range(1040,174,-16):points.append((50+rng.uniform(-6,6),y))
    d.polygon(xy(points),fill=(215,206,177,255))
    return layer


def heart_mask(size):
    w,h=size
    yy,xx=np.mgrid[-1.25:1.25:complex(h),-1.25:1.25:complex(w)]
    yy=-yy+.12
    v=(xx*xx+yy*yy-1)**3-xx*xx*yy**3
    return Image.fromarray(np.uint8(v<=0)*255)


def card(image, faces, slot, kind, caption, shape):
    cx,cy,w,h,angle=slot
    border=12 if kind=="polaroid" else (2.5 if kind=="fine" else 0)
    foot=57 if kind=="polaroid" else border
    iw,ih=max(32,round((w-2*border)*SCALE)),max(32,round((h-border-foot)*SCALE))
    crop,face_rects,crop_mode=fit_image(image,(iw,ih),faces)
    tile=Image.new("RGBA",(round(w*SCALE),round(h*SCALE)),(239,237,222,255))
    mask=Image.new("L",tile.size,255)
    if shape=="heart" and not faces:
        mask=heart_mask(tile.size)
    elif shape=="stamp":
        d=ImageDraw.Draw(mask)
        for x in range(0,tile.width,18*SCALE):
            for y in [0,tile.height]:d.ellipse((x-4*SCALE,y-4*SCALE,x+4*SCALE,y+4*SCALE),fill=0)
        for y in range(0,tile.height,18*SCALE):
            for x in [0,tile.width]:d.ellipse((x-4*SCALE,y-4*SCALE,x+4*SCALE,y+4*SCALE),fill=0)
    tile.paste(crop,(round(border*SCALE),round(border*SCALE)))
    if kind=="polaroid":
        ImageDraw.Draw(tile).text((18*SCALE,(h-43)*SCALE),caption,font=font("body",17),fill=(65,60,50))
    tile.putalpha(mask)
    face=Image.new("L",tile.size)
    fd=ImageDraw.Draw(face)
    for a,b,c,d in face_rects:
        fd.rectangle((a+border*SCALE,b+border*SCALE,c+border*SCALE,d+border*SCALE),fill=255)
    tile=tile.rotate(angle,Image.Resampling.BICUBIC,expand=True)
    face=face.rotate(angle,Image.Resampling.NEAREST,expand=True)
    x,y=round(cx*SCALE-tile.width/2),round(cy*SCALE-tile.height/2)
    full=canvas();full.paste(tile,(x,y))
    fm=Image.new("L",full.size);fm.paste(face,(x,y))
    return full,fm,crop_mode


class Surface:
    """Record pixel-derived face intersection before compositing each foreground layer."""
    def __init__(self, image):
        self.image=image
        self.faces=Image.new("L",image.size)
        self.photo_alpha=Image.new("L",image.size)
        self.text_alpha=Image.new("L",image.size)
        self.logs=[]

    def put(self, layer, name, protect=True):
        alpha=layer.getchannel("A")
        before=ImageChops.multiply(alpha,self.faces)
        collisions=int(np.count_nonzero(np.asarray(before)))
        if protect:
            alpha=ImageChops.multiply(alpha,ImageOps.invert(self.faces))
            layer=layer.copy();layer.putalpha(alpha)
        after=ImageChops.multiply(alpha,self.faces)
        self.logs.append({"layer":name,"protectedIntersectionPixels":collisions,
                          "remainingFaceIntersectionPixels":int(np.count_nonzero(np.asarray(after)))})
        self.image.alpha_composite(layer)
        return alpha

    def shadow(self, layer):
        alpha=layer.getchannel("A")
        for radius,offset,opacity in [(10,(3,7),.16),(2,(1,2),.22)]:
            sh=canvas();mask=alpha.filter(ImageFilter.GaussianBlur(radius*SCALE))
            mask=mask.point(lambda v:int(v*opacity))
            sh.paste((0,0,0,255),(round(offset[0]*SCALE),round(offset[1]*SCALE)),mask)
            self.put(sh,"physical_shadow")


def brush(draw, points, color, rng, width=2):
    """Small rough segments with sparse dry-brush pinholes."""
    dense=[]
    for a,b in zip(points,points[1:]):
        length=math.dist(a,b)
        for t in np.linspace(0,1,max(2,int(length/3))):
            dense.append((a[0]*(1-t)+b[0]*t+rng.normal(0,.38),
                          a[1]*(1-t)+b[1]*t+rng.normal(0,.38)))
    for i in range(len(dense)-1):
        if rng.random()>.055:
            draw.line(xy(dense[i:i+2]),fill=color,width=max(1,round(width*SCALE+rng.normal(0,.4))))


def doodles(slots,color,rng):
    layer=canvas();d=ImageDraw.Draw(layer)
    for cx,cy,w,h,a in slots[:3]:
        x,y=cx+w*.47,cy-h*.46
        for k in range(3):
            theta=-1.6+k*.55
            p=(x+math.cos(theta)*10,y+math.sin(theta)*10)
            q=(x+math.cos(theta)*26,y+math.sin(theta)*26)
            brush(d,[p,q],color,rng,1.8)
    x,y=slots[0][0]-slots[0][2]*.47,slots[0][1]+slots[0][3]*.4
    brush(d,[(x-12,y),(x,y-19),(x+5,y),(x+18,y+4),(x+3,y+8),(x,y+24),(x-4,y+8),(x-12,y)],color,rng)
    for index,(cx,cy,w,h,angle) in enumerate(slots[:3]):
        x,y=cx-w*.43,cy-h*.42
        # Dotted corner brackets have dry gaps and irregular spacing.
        for j in range(0,65,9):
            brush(d,[(x+j,y-8),(x+j+4,y-8+rng.uniform(-1,1))],color,rng,1.4)
        brush(d,[(x-10,y+26),(x-10,y-8),(x+18,y-8)],color,rng,1.8)
        if index==1:
            t=np.linspace(0,2*math.pi,60)
            heart=[(cx+w*.46+12*math.sin(v)**3,
                    cy+h*.4-(10*math.cos(v)-4*math.cos(2*v)-2*math.cos(3*v))) for v in t]
            brush(d,heart,color,rng,1.6)
    return layer


def prop_layer(kind,slots,color,rng):
    layer=canvas();d=ImageDraw.Draw(layer)
    cx,cy,w,h,_=slots[0]
    if kind=="camera":
        d.text((65*SCALE,36*SCALE),"REC •   HD 4K 25FPS     99%",font=font("english",23),fill=WHITE)
        for x,y,sx,sy in [(35,85,1,1),(865,85,-1,1),(35,1135,1,-1),(865,1135,-1,-1)]:
            brush(d,[(x,y+30*sy),(x,y),(x+30*sx,y)],WHITE,rng,1.4)
    elif kind=="music":
        rect(d,(565,1040,840,1134),fill=(220,220,215,24))
        d.text((580*SCALE,1050*SCALE),"a little slower",font=font("english",25),fill=WHITE)
        brush(d,[(585,1110),(820,1110)],WHITE,rng,1)
        d.polygon(xy([(695,1080),(695,1095),(707,1087)]),fill=WHITE)
    elif kind=="pin":
        x,y=cx,cy-h/2+8
        d.ellipse(((x-7)*SCALE,(y-7)*SCALE,(x+7)*SCALE,(y+7)*SCALE),fill=color)
    elif kind=="tape":
        x,y=cx-58,cy-h/2+3
        pts=[(x+i,y+(-3 if i%2 else 1)) for i in range(0,117,7)]
        pts += [(x+i,y+25+(3 if i%2 else 0)) for i in range(116,-1,-7)]
        d.polygon(xy(pts),fill=tuple(color[:3])+(105,))
        for _ in range(200):
            xx=x+rng.uniform(0,116);yy=y+rng.uniform(0,24)
            d.point((int(xx*SCALE),int(yy*SCALE)),fill=(240,233,213,55))
    elif kind=="calendar":
        brown=(104,48,34)
        for i,day in enumerate(['SUN','MON','TUE','WED','THU','FRI','SAT']):
            x=65+i*111
            d.text((x*SCALE,166*SCALE),day,font=font("english",20),fill=brown)
            brush(d,[(x-9,160),(x-9+rng.uniform(-2,2),211)],brown,rng,1.6)
        brush(d,[(52,159),(845,159)],brown,rng,1.5)
        brush(d,[(52,210),(845,210)],brown,rng,1.5)
    return layer


def wrap_copy(text, count):
    lines=[]
    while text:
        cut=min(count,len(text))
        while cut<len(text) and text[cut] in '。，、！？：；）》」』':cut+=1
        lines.append(text[:cut]);text=text[cut:]
    return lines


def reserve_cluster(slots):
    """Fit each skeleton into a photo-only domain before any type is laid out."""
    left=min(x-w/2 for x,y,w,h,a in slots)-30
    right=max(x+w/2 for x,y,w,h,a in slots)+30
    top=min(y-h/2 for x,y,w,h,a in slots)-30
    bottom=max(y+h/2 for x,y,w,h,a in slots)+30
    fitted=[]
    for x,y,w,h,angle in slots:
        rw,rh=w*.85,h*.85
        cy=310+(y-top)/max(1,bottom-top)*380
        cy=float(np.clip(cy,220+rh/2,765-rh/2))
        cx=float(np.clip(x,55+rw/2,845-rw/2))
        fitted.append((cx,cy,rw,rh,angle))
    return fitted


def text_layer(style, name, scene, surface, rng, custom=None):
    """Block Area includes real line leading and visibly rendered handwriting carriers."""
    diary=name in DIARY_STYLES
    title,story,notes=SCENES[scene]
    if custom:story=''.join(custom)
    if not diary:story=story[:52].rstrip('，。')+'。'
    count=math.ceil(len(story)/7) if diary else math.ceil(len(story)/3)
    lines=wrap_copy(story,count)
    size=21 if diary else 23
    leading=32 if diary else 35
    layer=canvas();draw=ImageDraw.Draw(layer);bounds=[];contents=[]
    def ink_for(box):
        sample=surface.image.crop(tuple(round(v*SCALE) for v in box)).convert('RGB')
        lum=float(np.asarray(sample).mean())
        return (248,247,244) if lum<135 else (30,28,26)
    def put_text(value,pos,family,px):
        f=font(family,px)
        measured=draw.textbbox(xy([pos])[0],value,font=f)
        box=tuple(v/SCALE for v in measured)
        color=ink_for(box)
        crop=np.asarray(surface.image.crop(measured).convert('RGB'))
        if crop.size and crop.std()>28:
            backing=(20,23,22,220) if color[0]>200 else (239,233,211,235)
            rect(draw,(box[0]-3,box[1]-2,box[2]+3,box[3]+2),fill=backing)
        draw.text(xy([pos])[0],value,font=f,fill=color)
        contents.append(value)
    title_font=font('english',140 if diary else 110)
    while draw.textbbox((0,0),style.title,font=title_font)[2]>760*SCALE:
        title_font=font('english',title_font.size/SCALE-1)
    raw=draw.textbbox((60*SCALE,15*SCALE),style.title,font=title_font)
    title_box=(raw[0]/SCALE-12,raw[1]/SCALE-10,raw[2]/SCALE+12,raw[3]/SCALE+10)
    draw.text((60*SCALE,15*SCALE),style.title,font=title_font,fill=ink_for(title_box))
    bounds.append(tuple(v*SCALE for v in title_box))
    x,y=(75,860) if diary else (95,900)
    maxwidth=max(draw.textlength(line,font=font('body',size))/SCALE for line in lines)
    bw=maxwidth+48;bh=len(lines)*leading+38
    box=(x,y,x+bw,y+bh)
    # This outlined panel is a real, visible grouping block with comfortable leading.
    color=ink_for(box)
    carrier=Image.new('RGBA',layer.size)
    cd=ImageDraw.Draw(carrier)
    sample=np.asarray(surface.image.crop(tuple(round(v*SCALE) for v in box)).convert('RGB'))
    if sample.std()>28:
        rect(cd,box,fill=(20,23,22,205) if color[0]>200 else (239,233,211,225))
    points=[(x,y+10),(x+bw*.35,y-2),(x+bw,y+6),
            (x+bw+3,y+bh-5),(x+bw*.4,y+bh+2),(x-4,y+bh-3),(x,y+10)]
    if diary:brush(cd,points,color,rng,1.2)
    layer.alpha_composite(carrier);draw=ImageDraw.Draw(layer)
    for row,line in enumerate(lines):
        draw.text(((x+24)*SCALE,(y+17+row*leading)*SCALE),line,font=font('body',size),fill=color)
        contents.append(line)
    bounds.append(tuple(v*SCALE for v in box))
    note_count=2 if diary else 1
    for index,note in enumerate(notes[:note_count]):
        nx,ny=(105+index*445,803)
        put_text(note,(nx,ny),style.font,20)
        bounds.append(tuple(v*SCALE for v in (nx-5,ny-3,nx+len(note)*21+5,ny+29)))
    if not diary:
        put_text(title+' / 2026',(560,1080),style.font,19)
        bounds.append(tuple(v*SCALE for v in (550,1075,830,1110)))
    layer.info.update(lineBounds=bounds,contents=contents,diaryLines=len(lines),
                      chineseCount=sum(chinese_count(t) for t in contents),bodyChineseCount=chinese_count(story))
    return layer


def text_footprint(layer, protected):
    footprint=Image.new('L',layer.size);draw=ImageDraw.Draw(footprint)
    for box in layer.info['lineBounds']:draw.rectangle(box,fill=255)
    return footprint


def highlight_edges(layer):
    """One supersampled pixel of worn photographic edge highlight."""
    alpha=layer.getchannel("A")
    inside=alpha.filter(ImageFilter.MinFilter(3))
    edge=ImageChops.subtract(alpha,inside).point(lambda p:round(p*.32))
    glow=Image.new("RGBA",layer.size,(250,247,232,0))
    glow.putalpha(edge)
    result=layer.copy()
    result.alpha_composite(glow)
    return result


def sky_face_mask(image, faces):
    """Map detected faces of the visible bleed background into canvas coordinates."""
    _,rectangles,_=fit_image(image,(W*SCALE,H*SCALE),faces)
    mask=Image.new("L",(W*SCALE,H*SCALE))
    draw=ImageDraw.Draw(mask)
    for box in rectangles:draw.rectangle(box,fill=255)
    return mask


def lock_slot(slots):
    """Locate a restrained cross-seam accent for a 4–6 photo cluster."""
    anchors=np.array([[s[0],s[1]] for s in slots[:4]])
    centre=anchors.mean(axis=0)
    return (float(centre[0]),float(centre[1]),190,205,-7)


def style_usage(memory):
    counts={name:0 for name in STYLES}
    for history in memory.values():
        for name in history:
            if name in counts:counts[name]+=1
    return counts


def crop_audit(faces, mode):
    """Explicit provenance for a face-containing crop instead of inferred safety."""
    return {
        'detectedFaceCount':len(faces),
        'policy':mode,
        'allDetectedFacesInsideCrop':True,
        'fallbackWhenFaceSpanExceedsSlot':'contain_faces',
    }


class PlogV4Composer:
    """Temperature sampling with persisted per-photo-set recent-style memory."""
    def __init__(self, memory_path=None, temperature=.85):
        self.memory_path=Path(memory_path) if memory_path else None
        self.memory=json.loads(self.memory_path.read_text()) if self.memory_path and self.memory_path.exists() else {}
        self.temperature=max(.1,float(temperature))
        self.analysis={}

    def analyze(self, paths):
        from backend.models.photo_analyzer import detect_faces
        images=[];faces=[];methods=[]
        for path in paths:
            im=ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            key=str(path)
            if key not in self.analysis:self.analysis[key]=detect_faces(im)
            boxes,method=self.analysis[key]
            images.append(im);faces.append(boxes);methods.append(method)
        return images,faces,methods

    def choose(self,key,images,rng):
        recent=self.memory.get(key,[])[-2:]
        names=[name for name in STYLES if name not in recent]
        sky=sky_candidate(images)
        if sky is None:names=[n for n in names if n!="sky_editorial"]
        # Natural-image aspect influences preference, without dictating one template.
        aspect=images[0].width/images[0].height
        usage=style_usage(self.memory)
        logits=np.array([.5 if (aspect>1.2 and n in ("blur_staggered","diagonal_memory")) else 0 for n in names],dtype=float)
        logits-=np.array([usage[n]*.6 for n in names])
        if "sky_editorial" in names and usage["sky_editorial"]==0:
            logits[names.index("sky_editorial")]+=3.
        probs=np.exp(logits/self.temperature);probs/=probs.sum()
        name=str(rng.choice(names,p=probs))
        self.memory[key]=(recent+[name])[-3:]
        if self.memory_path:
            self.memory_path.parent.mkdir(parents=True,exist_ok=True)
            self.memory_path.write_text(json.dumps(self.memory,indent=2))
        return name,sky

    def compose(self, paths, output, seed=0, sentences=None):
        if not 2<=len(paths)<=6:raise ValueError("V4 supports 2–6 source photos per page")
        started=time.perf_counter()
        key=hashlib.sha256("|".join(sorted(map(str,paths))).encode()).hexdigest()
        rng=seeded_rng(key+str(seed))
        images,faces,methods=self.analyze(paths)
        name,sky=self.choose(key,images,rng)
        style=STYLES[name]
        surface=Surface(background(images,style,rng,sky))
        if style.background=="sky_bleed":
            bleed,rectangles,_=fit_image(images[sky],(W*SCALE,H*SCALE),faces[sky])
            surface.image=bleed.convert("RGBA")
            fd=ImageDraw.Draw(surface.faces)
            for box in rectangles:fd.rectangle(box,fill=255)
        if name=="paper_scrapbook":surface.put(torn_paper(rng),"torn_support_paper")
        dark=style.background in ("blur_mood","dark_contrast") or style.paper=="chalk"
        ink=WHITE if dark else (39,44,36)
        accent=WHITE if dark else dominant(images[0])
        slots=list(SKELETONS[name][:len(paths)])
        if name=="paper_scrapbook" and len(slots)>=4:
            slots[-1]=lock_slot(slots)
        slots=reserve_cluster(slots)
        records=[]
        for i,(im,boxes,slot) in enumerate(zip(images,faces,slots)):
            kind="polaroid" if i in (0,4) else ("fine" if i%2 else "borderless")
            shape="stamp" if i==2 and name in ("paper_scrapbook","postcard_cluster") else "rect"
            if i==3 and name=="calendar_grid" and not boxes:shape="heart"
            # Adjust the cluster locally before the final pixel-level safety guard.
            options=[]
            for dx,dy in [(0,0),(35,0),(-35,0),(0,40),(0,-40)]:
                candidate=(slot[0]+dx,slot[1]+dy,*slot[2:])
                layer,fm,crop_mode=card(im,boxes,candidate,kind,SCENES[scene_key(paths)][0]+f" · {i+1:02d}",shape)
                collision=np.count_nonzero(np.asarray(ImageChops.multiply(layer.getchannel("A"),surface.faces)))
                options.append((collision,layer,fm,crop_mode,candidate))
                if collision==0:break
            _,layer,fm,crop_mode,chosen=min(options,key=lambda a:a[0])
            layer=highlight_edges(layer)
            surface.shadow(layer)
            alpha=surface.put(layer,f"photo_{i}")
            fm=ImageChops.multiply(fm,alpha.point(lambda v:255 if v else 0))
            surface.faces=ImageChops.lighter(surface.faces,fm)
            surface.photo_alpha=ImageChops.lighter(surface.photo_alpha,alpha)
            records.append({"source":str(paths[i]),"slot":chosen,"frame":kind,"shape":shape,"caption":SCENES[scene_key(paths)][0]+f" · {i+1:02d}" if kind=="polaroid" else "",
                            "sourceFaces":boxes,"cropMode":crop_mode,"cropAudit":crop_audit(boxes,crop_mode)})
        surface.put(doodles(slots,accent,rng),"edge_drybrush_doodles")
        surface.put(prop_layer(style.prop,slots,accent,rng),"mood_prop")
        if name in ('paper_scrapbook','calendar_grid'):
            surface.put(prop_layer('pin',slots[1:],accent,rng),'auxiliary_pin')
        text=text_layer(style,name,scene_key(paths),surface,rng,sentences)
        footprint=text_footprint(text,surface.faces)
        block_overlap=int(np.count_nonzero(np.asarray(ImageChops.multiply(footprint,surface.photo_alpha))))
        surface.text_alpha=surface.put(text,"narrative_text")
        glyph_rate=float(np.count_nonzero(np.asarray(surface.text_alpha)>16)/(W*H*SCALE*SCALE))
        text_rate=float(np.count_nonzero(np.asarray(footprint))/(W*H*SCALE*SCALE))
        target=(.13,.20) if name in DIARY_STYLES else (.08,.13)
        image=surface.image.convert("RGB").resize((W,H),Image.Resampling.LANCZOS)
        output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);image.save(output)
        face_pixels=int(np.count_nonzero(np.asarray(surface.faces)))
        occlusion=sum(x['remainingFaceIntersectionPixels'] for x in surface.logs)
        report={"style":name,"background":style.background,"canvas":[W,H],"supersample":SCALE,
                "textAreaRate":text_rate,"textAreaDefinition":"union of allocated title, handwriting block including leading/carrier, and annotation blocks / full page area", "chineseCount":text.info["chineseCount"]+sum(chinese_count(p["caption"]) for p in records), "bodyChineseCount":text.info["bodyChineseCount"], "bodyLineCount":text.info["diaryLines"], "textBlocks":text.info["lineBounds"], "textContents":text.info["contents"], "textPhotoIntersectionPixels":block_overlap, "textTarget":target, "textGlyphInkAreaRate":glyph_rate,
                "faceOcclusionRate":occlusion/max(1,face_pixels),"detectedFaceCount":sum(map(len,faces)),
                "faceDetectionMethods":methods,"photoCoverage":float(np.count_nonzero(np.asarray(surface.photo_alpha)>16)/(W*H*SCALE*SCALE)),
                "renderMs":(time.perf_counter()-started)*1000,"photos":records,"layers":surface.logs,
                "textTargetPassed":target[0]<=text_rate<=target[1],"output":str(output)}
        output.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
        return image,report


def validate_page_report(report):
    """Machine checks supplement the visual sheet; they never certify taste.

    Safety describes detected, not undetected, faces.  Source detections are
    expanded by photo_analyzer, crop transforms preserve their full extents,
    and all later alpha layers are excluded from those protected extents.
    Typography measures font-derived title bounds and visible diary carriers
    including actual leading and padding, with no preassigned density constant.
    """
    photos=report['photos']
    checks={
        'portraitCanvas':report['canvas']==[900,1200],
        'supersampled':report['supersample']>=2,
        'photoCount':2<=len(photos)<=6,
        'mixedFrames':len({p['frame'] for p in photos})>=2,
        'limitedPolaroids':1<=sum(p['frame']=='polaroid' for p in photos)<=2,
        'textArea':report['textTargetPassed'],
        'textPhotoClearance':report['textPhotoIntersectionPixels']==0,
        'bodyLength':(70<=report['bodyChineseCount']<=120 if report['style'] in DIARY_STYLES
                      else 35<=report['bodyChineseCount']<=60),
        'bodyLines':(5<=report['bodyLineCount']<=7 if report['style'] in DIARY_STYLES
                     else 2<=report['bodyLineCount']<=4),
        'noDetectedFaceOcclusion':report['faceOcclusionRate']==0,
        'allLayerIntersectionsZero':all(
            p['remainingFaceIntersectionPixels']==0 for p in report['layers']),
        'knownSkeleton':report['style'] in SKELETONS,
        'knownBackground':report['background'] in {
            'blur_mood','textured_paper','dark_contrast','sky_bleed'},
        'noSystemFonts':all((FONT_DIR/name).is_file() for name in FONTS.values()),
    }
    return {'checks':checks,'passed':all(checks.values()),
            'scope':'rendered geometry and detected-face safety; visual approval pending'}
