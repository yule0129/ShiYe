"""Photo and annotation geometry shared by the scrapbook layout and renderer."""
from __future__ import annotations

from collections import deque
import math

import numpy as np

from backend.models.plog_aesthetic_scorer import area, bounds, guard_boxes, intersection


TILTS = {
    'denim_cloud': (0,-4,5,-3), 'kraft_torn': (-3,6,-4,4),
    'editorial_magazine': (0,0,-3,0), 'film_polaroid': (0,-3,3,0),
    'dopamine_collage': (4,-6,5,-3),
}


def tilt_frames(frames, photos, style, page_width, lowest, notes):
    for i, frame in enumerate(frames):
        wanted = TILTS[style][i%4]
        for theta in dict.fromkeys((wanted,math.copysign(3,wanted) if wanted else 0,0)):
            frame['rotation'] = theta
            outside = bounds(frame)
            if outside[0] < 20 or outside[0]+outside[2] > page_width-20 or outside[1] < lowest:
                continue
            if any(area(intersection(outside, note)) for note in notes):
                continue
            if any(area(intersection(outside,g)) for f in frames[:i] for g in guard_boxes(f,photos[f['index']])):
                continue
            if any(area(intersection(bounds(f),g)) for f in frames[i+1:] for g in guard_boxes(frame,photos[frame['index']])):
                continue
            break
        else:
            frame['rotation'] = 0
        frame['shape'] = ('rounded' if style in ('denim_cloud','dopamine_collage')
                          or frame['role']=='detail' else 'rect')
        frame['radius'] = min(26 if frame['role']=='detail' else 11, int(frame['edge']*3.3)) if frame['shape']=='rounded' else 0
        if frame['role']=='detail' and style in ('denim_cloud','dopamine_collage','kraft_torn'):
            x,y,w,h=frame['box']
            radius=min(w,h-frame['foot'])/2-2
            cx,cy=x+w/2,y+(h-frame['foot'])/2
            ix,iy,iw,ih=frame['image']
            safe=radius>51 and all(
                math.hypot(ix+(fx+dx)*iw-cx,iy+(fy+dy)*ih-cy)<radius-7
                for fx,fy,fw,fh in photos[frame['index']].faces for dx in (0,fw) for dy in (0,fh))
            if safe:
                frame['shape']='circle'
                frame['circle']=(cx,cy,radius)


SCENE_NOTES = (
    (('夜市','市集','摊位'), ('摊位要慢慢逛，照片也要慢慢翻。','夜市那一小段，想和你们留在同一页。','走到想停的地方，就留下这一张。')),
    (('书店','图书','书架'), ('逛书架时的慢节奏，也值得单独留一张。','这张就夹在书签旁边，下回接着逛。','我把书店这一角留着，哪天还想再进去。')),
    (('展厅','展览','画展'), ('一起看展时，最有意思的是大家停在不同地方。','把这一个角度留着，像把展厅的一小块带回来。','这张放近一点，想起我们一起慢慢走的样子。')),
    (('灯暗','演出','音乐','现场','舞台'), ('散场以后再翻这张，还有一点没走完的感觉。','灯亮灯暗之间，这一格舍不得删。','这张和旁边那张并排，像从两个人的位置回到现场。')),
    (('咖啡','探店','咖啡馆'), ('这张留给那一会儿不用赶时间的我们。','坐下来才能看见的小角落，放在页边就好。','把大家各自喜欢的角度放一处，再慢慢翻。')),
    (('手作','陶艺','手工'), ('做的时候只顾着手上的事，照片替我们留了旁边。','不光留做好的那一张，中途的小片刻也想存起来。','有人在做，有人在拍。轮到翻手账时才都看见。')),
    (('海边','山路','旅行','郊游'), ('喜欢沿途停下来的这一小段。','把在路上互相拍到的照片放在一起。','哪天想再走一趟，就从这一张开始翻。')),
)


def scene_note(story,index):
    for terms,lines in SCENE_NOTES:
        if any(term in story.get('scene','') for term in terms):
            return lines[index%len(lines)]
    return ''


def annotation(photo, frame, story):
    """Keep captions grounded in the photographer, page and optional original note."""
    member=story.get('member')
    supplied=photo.caption.strip()
    if supplied and not member:
        return supplied, photo.id
    role=frame['role']
    index=frame['index']
    scene_copy=scene_note(story,index)
    if member:
        tone=story.get('tone','warm')
        own=photo.member==member
        if photo.id==story.get('portraitPhoto'):
            copy='原来我也在这一页里。多亏朋友，帮我留住了这一张。'
        elif own:
            own_voice={
                'warm': ('这张是我留的。以后翻回来，还记得我们是一起去的。','我挑了这一张。喜欢的片刻就该多留一会儿。'),
                'playful': ('这张我先认领。谁说负责拍照的人没有主角戏？','我拍的这张，先存为本次出门的名场面。'),
                'quiet': ('我想把这一张单独留着，给今天一个可以回去的地方。','我的镜头从这里停了一会儿。那天就这样留了下来。'),
            }
            rows=own_voice.get(tone,own_voice['warm'])
            copy=rows[index%len(rows)]
        elif role=='bts':
            copy='我后来才看到朋友这一张。原来那天，从旁边看是这样的。'
        else:
            copies={
                'warm': ('朋友拍了这一张。我把它留在这里，和我的记忆拼在一起。','我想把大家拍下的画面放在一处，回去也能慢慢翻。'),
                'playful': ('这张算朋友补交的证据。我翻到的时候，才知道还有这个角度。','朋友的镜头也得入选。谁让我自己只顾着拍另一边。'),
                'quiet': ('这一张从朋友那儿借来。它替我留住了同一天的另一面。','我想和我的照片一起留着它。那些没来得及看的，也都收在这一页。'),
            }
            rows=copies.get(tone,copies['warm'])
            copy=rows[index%len(rows)]
        if scene_copy and not supplied and not photo.id==story.get('portraitPhoto'):
            if tone=='quiet':
                copy=f'我想留着这一张。{scene_copy}'
            elif tone=='playful':
                copy=f'这一格我先收下。{scene_copy}'
            elif own:
                copy=f'我拍了这一张。{scene_copy}'
            else:
                copy=f'朋友替我留下这一边。{scene_copy}'
        if supplied:
            copy += f' 原话「{supplied}」'
        return copy, photo.id if supplied else None

    photographer=photo.member_name
    who=photographer or '同行的朋友'
    lines={
        'hero': (f'{who}留了这张，给这次出门当封面。', '翻回来的时候，想从这一张开始。'),
        'detail': ('这一小块也舍不得略过。再凑近一点，放进手账的边角。','大的画面翻过去，这一小处还想多看一眼。'),
        'bts': ('每个人忙着拍自己的那一张，旁边那个人也举起了相机。','照片的背面，也留了个位置给一直在拍的人。'),
        'support': (f'{who}从另一边拍了一张，正好和我的放在一起。','同一天还能收到另一种看法，放在这里慢慢看。','这一张留给以后。哪天想起这次出门，再一起翻。'),
    }[role]
    if scene_copy and (role in ('detail','support') or index%2==0):
        return scene_copy,None
    return lines[index%len(lines)],None


def routed_link(a, b, obstacles, width, height):
    """Route through the actual free cells between frames and paper notes."""
    step=11
    cols, rows = width//step,height//step
    ys,xs=np.ogrid[:rows,:cols]
    blocked = np.zeros((rows,cols),dtype=bool)
    for x,y,w,h in obstacles:
        blocked |= (xs*step+step//2>=x-7)&(xs*step+step//2<=x+w+7)&(ys*step+step//2>=y-7)&(ys*step+step//2<=y+h+7)
    blocked[:,0]=blocked[:,-1]=True
    blocked[0]=blocked[-1]=True
    def gates(frame):
        x,y,w,h=bounds(frame)
        px,py=xs*step+step//2,ys*step+step//2
        dx=np.maximum(0,np.maximum(x-px,px-(x+w)))
        dy=np.maximum(0,np.maximum(y-py,py-(y+h)))
        distance=dx+dy
        found=np.argwhere((distance<=38)&(distance>=9)&~blocked)
        return [tuple(map(int,p)) for p in found]
    start, goals=gates(a),set(gates(b))
    goals.difference_update(start)
    if not start or not goals:
        return None
    q=deque(start)
    parents={p:None for p in start}
    end=None
    while q:
        p=q.popleft()
        if p in goals:
            end=p
            break
        y,x=p
        for n in ((y,x+1),(y+1,x),(y,x-1),(y-1,x)):
            yy,xx=n
            if 0<=yy<rows and 0<=xx<cols and not blocked[n] and n not in parents:
                parents[n]=p
                q.append(n)
    if end is None:
        return None
    trail=[]
    while end is not None:
        trail.append((end[1]*step+step//2,end[0]*step+step//2))
        end=parents[end]
    trail.reverse()
    if len(trail)<2:
        return None
    turns=[trail[0]]+[b for a,b,c in zip(trail,trail[1:],trail[2:]) if (a[0]!=c[0] and a[1]!=c[1])]+[trail[-1]]
    start=turns[0]
    path=f'M{start[0]} {start[1]}'
    sampled=[start]
    for i in range(1,len(turns)-1):
        x,y=turns[i]
        then,nxt=turns[i-1],turns[i+1]
        d=min(5, math.dist(then,(x,y))/2, math.dist(nxt,(x,y))/2)
        def toward(point):
            length=math.dist((x,y),point)
            return (x+d*(point[0]-x)/length,y+d*(point[1]-y)/length)
        v,w=toward(then),toward(nxt)
        path+=f' L{v[0]:g} {v[1]:g} Q{x} {y} {w[0]:g} {w[1]:g}'
        sampled += [tuple((1-t)**2*u+2*(1-t)*t*c+t*t*z for u,c,z in zip(v,(x,y),w))
                    for t in (0,.25,.5,.75,1)]
    if len(turns)==2:
        x,y=start
        end_x,end_y=turns[-1]
        dx,dy=end_x-x,end_y-y
        length=math.hypot(dx,dy)
        a=(x+dx/3-3*dy/length,y+dy/3+3*dx/length)
        b=(x+dx*2/3-3*dy/length,y+dy*2/3+3*dx/length)
        path+=f' C{a[0]:g} {a[1]:g} {b[0]:g} {b[1]:g} {end_x} {end_y}'
        sampled.extend(tuple((1-t)**3*u+3*(1-t)**2*t*v+3*(1-t)*t*t*w+t**3*z
                             for u,v,w,z in zip(start,a,b,turns[-1])) for t in (.2,.4,.6,.8,1))
    else:
        path+=f' L{turns[-1][0]} {turns[-1][1]}'
        sampled.append(turns[-1])
    for px,py in sorted(trail,key=lambda p:math.dist(p,trail[len(trail)//2])):
        for x in (px-66,px-110,px+6):
            for y in (py-15,py-34,py+6):
                box=(x,y,128,32)
                if x>=20 and y>=10 and x+128<=width-20 and y+32<=height-10 and not any(
                    area(intersection(box,item)) for item in obstacles):
                    return path,sampled,box
    return path,sampled,None


KINSOKU_START=set('。，、！？：；」』）》】〕〉”’…,.!?;:)]}')
KINSOKU_END=set('「『（《【〔〈“‘([{')

def kinsoku_wrap(value,measure,width,maximum):
    lines=[]
    for paragraph in value.splitlines():
        rest=paragraph.strip().lstrip(''.join(KINSOKU_START))
        while rest:
            n=1
            while n<len(rest) and measure(rest[:n+1])<=width:n+=1
            if n<len(rest):
                while n>1 and (rest[n] in KINSOKU_START or rest[n-1] in KINSOKU_END):n-=1
                # Very narrow columns may need hanging punctuation rather than
                # a punctuation-only next line. No synthetic glyph substitutes.
                if n==1 and rest[n:n+1] in KINSOKU_START:n+=1
            line,rest=rest[:n],rest[n:]
            if line and line[0] in KINSOKU_START and lines:lines[-1]+=line[0];line=line[1:]
            if line:lines.append(line)
    if len(lines)>maximum:
        lines=lines[:maximum];last=lines[-1]
        while last and measure(last+'…')>width:last=last[:-1]
        lines[-1]=last+'…'
    return lines


def text_bounds(text):
    x,y,w,h=text['box'];angle=math.radians(text.get('rotation',0));bw=abs(w*math.cos(angle))+abs(h*math.sin(angle));bh=abs(h*math.cos(angle))+abs(w*math.sin(angle))
    return (x+(w-bw)/2-1,y+(h-bh)/2-1,bw+2,bh+2)


def place_vertical_asides(frames, texts, width, height, style, palette):
    """Fit the user's vertical marginalia to measured empty paper pockets."""
    from backend.models.parametric_plog_engine import text_block
    for i, old in enumerate(texts):
        if not old.get('vertical'):continue
        obstacles=[bounds(f) for f in frames]+[text_bounds(t) for j,t in enumerate(texts) if j!=i]
        placed=None
        for size in (old['size'],max(13,old['size']-2),13):
            t=text_block(old['text'],(0,0,size+4,height),size,old['kind'],style,palette,old['field'],vertical=True,maximum=100,padding=2)
            t.update(bare=True,ink=old['ink'],fill=old['fill'],rotation=old.get('rotation',0))
            bw,bh=t['box'][2:]
            candidates=[]
            for x in (2,width-bw-2,6,width-bw-6,20,width-bw-20):
                for y in range(108,max(109,int(height-bh-8)),4):
                    t['box']=(x,y,bw,bh);b=text_bounds(t)
                    if b[0]<1 or b[1]<1 or b[0]+b[2]>width-1 or b[1]+b[3]>height-1:continue
                    if any(area(intersection(b,o)) for o in obstacles):continue
                    candidates.append((abs(x-old['box'][0])*.25+abs(y-old['box'][1]),x,y))
            if candidates:
                _,x,y=min(candidates);t['box']=(x,y,bw,bh);placed=t;break
        if placed:texts[i]=placed
