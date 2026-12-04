"""Parametric scrapbook layouts, face-safe placement and a shared render contract."""
from __future__ import annotations

import hashlib,json
from functools import lru_cache
import math
import os
from pathlib import Path
import random

import numpy as np

from backend.models.plog_page_geometry import annotation, routed_link, tilt_frames, text_bounds
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from backend.models.photo_analyzer import foreground_sticker

from backend.models.plog_aesthetic_scorer import (
    CARRIERS, FAMILIES, STYLE_NAMES, area, bounds, contrast, guard_boxes, intersection, rank_layouts, rgb, score_layout,
)

WIDTH = 720
STYLE = {
    'denim_cloud': dict(paper='#a7c5e7', note='#eff7fd', ink='#182e4c', accent='#3f669b',
                        frame='#f5f9fc', name='丹宁手绘', gaps=19, edge=9, radius=16),
    'kraft_torn': dict(paper='#d4b692', note='#fff0cb', ink='#4c2c28', accent='#98563c',
                      frame='#f6e7ce', name='牛皮纸手账', gaps=21, edge=10, radius=0),
    'editorial_magazine': dict(paper='#f2efe5', note='#f7f4ec', ink='#182221', accent='#476f60',
                               frame='#f7f4ec', name='留白杂志', gaps=26, edge=2, radius=0),
    'film_polaroid': dict(paper='#25262c', note='#f6e4bd', ink='#302420', accent='#ac7752',
                          frame='#eeebe4', name='暗房胶片', gaps=18, edge=11, radius=2),
    'dopamine_collage': dict(paper='#efb5d0', note='#fff49a', ink='#421e53', accent='#9b2871',
                             frame='#fff7f4', name='糖果剪贴', gaps=18, edge=8, radius=16),
}
RELATION_LABELS = {'bts': '被抓拍了哈哈', 'closeup': '近看细节绝了', 'reverse': '彼此镜头里的我们'}


def hex_color(values):
    return '#' + ''.join(f'{int(round(x)):02x}' for x in values)


def blend(a, b, amount):
    a = rgb(a) if isinstance(a, str) else a
    b = rgb(b) if isinstance(b, str) else b
    return hex_color([x*(1-amount)+y*amount for x, y in zip(a, b)])


def safe_ink(ink, fill):
    if contrast(ink, fill) >= 4.5:
        return ink
    return max(('#111111', '#ffffff'), key=lambda color: contrast(color, fill))


def palette_for(photos, style):
    preset = STYLE[style]
    weights = np.array([.5+p.colors[0][1] for p in photos])
    dominant = np.average([p.colors[0][0] for p in photos], axis=0, weights=weights)
    accent = np.average([p.colors[min(1, len(p.colors)-1)][0] for p in photos], axis=0, weights=weights)
    paper = blend(preset['paper'], dominant, .10 if style == 'film_polaroid' else .20)
    note = blend(preset['note'], dominant, .10)
    return dict(paper=paper, note=note, ink=safe_ink(preset['ink'], note),
                paperInk=safe_ink(preset['ink'], paper),
                accent=blend(preset['accent'], accent, .33), frame=blend(preset['frame'], dominant, .07))


def route_styles(photos):
    mean = float(np.mean([photo.brightness for photo in photos]))
    warmth = float(np.mean([photo.warmth for photo in photos]))
    variation = float(np.std([photo.brightness for photo in photos]))
    members = len({p.member for p in photos if p.member})
    affinity = dict(zip(STYLE_NAMES, (.8-abs(mean-.60), .64+warmth, .58+variation,
                                      1.03-mean, .58+.065*members)))
    return sorted(STYLE_NAMES, key=affinity.get, reverse=True)


@lru_cache(maxsize=160)
def font(size, heavy=False, serif=False, family=None):
    selected={'cute':'ZCOOLKuaiLe-Regular.ttf','longcang':'LongCang-Regular.ttf','brush':'MaShanZheng-Regular.ttf','script':'Caveat.ttf','handwriting':'LXGWWenKai-Regular.ttf'}.get(family)
    if selected:return ImageFont.truetype(str(Path(__file__).resolve().parents[2]/'public/fonts'/selected),size)
    custom = os.environ.get('PLOG_CJK_FONT')
    choices = ([custom] if custom else []) + (['/System/Library/Fonts/Supplemental/Songti.ttc'] if serif else []) + [str(Path(__file__).resolve().parents[2]/'public/fonts/LXGWWenKai-Regular.ttf'), '/System/Library/Fonts/Supplemental/Kaiti.ttc', '/System/Library/Fonts/STKaiti.ttf'] + (
        ['/System/Library/Fonts/Supplemental/Songti.ttc'] if serif else []
    ) + [
        '/System/Library/Fonts/STHeiti Medium.ttc' if heavy else '/System/Library/Fonts/STHeiti Light.ttc',
        '/System/Library/Fonts/PingFang.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 'C:/Windows/Fonts/msyh.ttc',
    ]
    for path in choices:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    raise RuntimeError('Plog rendering requires a CJK font. Set PLOG_CJK_FONT to its path.')


@lru_cache(maxsize=16000)
def glyph_metrics(value, size, heavy, serif, family=None):
    face = font(size, heavy, serif, family)
    mask = face.getmask(value)
    bbox = mask.getbbox()
    occupied = int(np.count_nonzero(np.asarray(mask)))
    return float(face.getlength(value)), (bbox[2]-bbox[0])*(bbox[3]-bbox[1]) if bbox else 0, occupied


def wrap(value, size, width, maximum, heavy, serif):
    from backend.models.plog_page_geometry import kinsoku_wrap
    return kinsoku_wrap(value,lambda v:glyph_metrics(v,size,heavy,serif)[0],width,maximum)


def text_block(value, box, size, kind, style, palette, field=None, vertical=False, maximum=3, padding=None):
    x, y, w, h = box
    heavy = kind in ('title', 'member')
    serif = style == 'editorial_magazine'
    if kind == 'date' and not any('\u4e00'<=c<='\u9fff' for c in value):
        family = 'script'
    elif style == 'editorial_magazine' and kind == 'title':
        family = 'serif'
    elif kind in ('title', 'aside', 'vertical_aside'):
        family = 'cute' if style in ('denim_cloud', 'dopamine_collage') and kind != 'vertical_aside' else 'longcang'
    else:
        family = 'handwriting'
    pad = padding if padding is not None else (4 if kind=='note' else 6) if not vertical else 4
    if vertical:
        lines = list(value.replace(' ', '')[:max(1, (h-2*pad)//(size+3))])
    else:
        from backend.models.plog_page_geometry import kinsoku_wrap
        lines = kinsoku_wrap(value,lambda v:glyph_metrics(v,size,heavy,serif,family)[0],w-2*pad,maximum)
    line_height = round(size*1.42) if kind=='note' else size+3
    actual_h = len(lines)*line_height + 2*pad
    stats = [glyph_metrics(line, size, heavy, serif, family) for line in lines]
    fill = palette['note'] if kind != 'member' else palette['frame']
    if style == 'editorial_magazine' or (style == 'film_polaroid' and kind in ('title', 'section')):
        fill = palette['paper']
    if style != 'editorial_magazine' and kind in ('title', 'section'):
        w = max(120, min(w, int(max((metric[0] for metric in stats), default=0))+2*pad+30))
    if kind=='date':w=min(w,math.ceil(max((metric[0] for metric in stats),default=0))+2*pad)
    return {'box': (x, y, w, actual_h), 'text': value, 'lines': lines, 'size': size,
            'fontFamily':family,'baselines':[-font(size,heavy,serif,family).getbbox(line,anchor='ls')[1] if line else 0 for line in lines],'rotation':0, 'kind': kind, 'field': field, 'vertical': vertical, 'lineHeight': line_height, 'padding': pad,
            'heavy': heavy, 'serif': serif, 'fill': fill, 'ink': safe_ink(palette['ink'], fill),
            'carrier': CARRIERS[STYLE_NAMES.index(style)],
            'lineArea': sum(metric[1] for metric in stats), 'inkArea': sum(metric[2] for metric in stats)}


def fit_image(box, ratio, edge, foot):
    x, y, w, h = box
    iw = max(1, min(w-2*edge, (h-edge-foot)*ratio))
    ih = max(1, iw/ratio)
    return (round(x+(w-iw)/2), round(y+edge+(h-edge-foot-ih)/2), max(1, round(iw)), max(1, round(ih)))


def row_partitions(indices):
    if not indices:
        yield []
    else:
        for size in range(1, min(len(indices), 3)+1):
            for rest in row_partitions(indices[size:]):
                yield [indices[:size], *rest]


def make_rows(photos, roles, family, variant, content_width, rng, flat=False):
    hero = roles['hero']
    priority = [i for i in range(len(photos)) if i != hero]
    if family == 'diptych':
        link = next((link for link in roles['links'] if link['kind'] == 'bts'),
                    next(iter(roles['links']), None))
        if link:
            connected = [link['from'], link['to']]
            priority = [i for i in connected if i != hero] + [i for i in priority if i not in connected]
    elif variant % 3 == 0:
        priority = priority[1:] + priority[:1]
    if roles['detail'] in priority and family == 'offset':
        priority.remove(roles['detail'])
        priority.insert(0, roles['detail'])

    if flat:
        ordered = [hero, *priority]
        return [ordered[i:i+2] for i in range(0, len(ordered), 2)]
    # Enumerate row partitions rather than assuming a fixed count or orientation.
    if family == 'radial' and len(photos) >= 5:
        ordered = priority[:2]+[hero]+priority[2:]
    else:
        ordered = [hero, *priority]
    target = {'radial': 231, 'offset': 258, 'editorial': 225, 'diptych': 215}[family] + rng.randrange(-24, 25)
    options = []
    for rows in row_partitions(ordered):
        hero_row = next(row for row in rows if hero in row)
        if len(rows) == 1 or (len(photos)>=6 and len(rows)>math.ceil(len(photos)/2)+1):
            continue
        if family == 'radial' and len(hero_row) > 1:
            continue
        if family == 'diptych' and len(hero_row) != 2:
            continue
        if family == 'offset' and len(hero_row) != (2 if variant%2 else 1):
            continue
        cost = 0.
        for row in rows:
            ratios = [min(2.6, max(.5, photos[i].ratio)) for i in row]
            raw_height = (content_width-20*(len(row)-1))/sum(ratios)
            if row != hero_row:
                cost += abs(math.log(raw_height/target)) + .26*(len(row)==1)
            else:
                cost += .10*abs(math.log(raw_height/(target*1.25)))
        if family == 'diptych' and link:
            cost += 1.1 * (not any(all(i in row for i in connected) for row in rows))
        options.append((cost+rng.uniform(0, .16), rows))
    return min(options, key=lambda pair: pair[0])[1] if options else [[hero], priority]


def place_frames(photos, roles, family, style, variant, top, left, right, rng, flat=False):
    spec = STYLE[style]
    gap, edge = spec['gaps'], spec['edge']
    compact = len(photos) >= 6
    if compact:
        gap = min(gap, 15)
    rows = make_rows(photos, roles, family, variant, right-left, rng, flat)
    hero = roles['hero']
    y = top
    frames = []
    for row_index, row in enumerate(rows):
        hero_row = hero in row
        if family == 'offset' and hero_row and len(row) == 2 and variant%2:
            row = list(reversed(row))
        ratios = [min(2.7, max(.48, photos[i].ratio)) for i in row]
        row_width = right-left
        span = row_width-gap*(len(row)-1)
        limit = (470 if len(photos) <= 4 else 396) if hero_row else (294 if len(row) == 1 else 315)
        if family == 'editorial' or style == 'editorial_magazine':
            limit -= 32
        if style == 'film_polaroid' and not hero_row:
            limit -= 18
        if compact:
            # Reserve one shallow caption strip per row and keep the full page within 2:1.
            available = (WIDTH*2-120-top)//len(rows)-68-gap
            limit = min(limit, max(99, int(available)))
        if flat:
            fractions = [1/len(row)]*len(row)
            height = min(229,limit) if compact else 229
        else:
            weighted = [r*(1.58 if i == hero else 1) for r, i in zip(ratios, row)]
            fractions = [v/sum(weighted) for v in weighted]
            height = min(limit, max(132, int(span/sum(ratios)+12)))
            if len(row) == 1:
                span = round(min(span, height*ratios[0]+2*edge))
        row_slack = row_width - (span+gap*(len(row)-1))
        x = left+row_slack*((.18 if row_index%2 else .83) if family == 'offset' else .5)
        for col, (index, fraction) in enumerate(zip(row, fractions)):
            width = max(50, round(span*fraction))
            is_hero = index == hero
            is_diptych = any(link['kind'] == 'bts' and index in (link['from'], link['to'])
                             for link in roles['links'][:2])
            role = ('hero' if is_hero else 'detail' if index == roles['detail'] else
                    'bts' if is_diptych else 'support')
            foot = edge+31 if style == 'film_polaroid' else edge+24
            frame_h = height if is_hero or len(row)==1 or flat else min(height, round(
                width/min(2.6, max(.52, photos[index].ratio))+edge+foot))
            if hero_row and not is_hero and not flat:
                frame_h = max(105, min(frame_h, round(.78*height)))
            shift = round((height-frame_h) * (.74 if family == 'offset' and col%2 else .43))
            box = (round(x), y+shift, width, frame_h)
            frames.append({'id': photos[index].id, 'index': index, 'box': box,
                           'image': fit_image(box, photos[index].ratio, edge, foot),
                           'role': role, 'memberColor': photos[index].member_color,
                           'row': row_index, 'edge': edge, 'foot': foot})
            x += width+gap
        y += height+gap
    return frames, y-gap


def optimize(frames, photos, left, right, top, bottom, variant):
    # Search both neighboring seams and the margin around the hero/main reading axis.
    guards = [[b for b in guard_boxes(f, photos[f['index']])] for f in frames]
    canvas_center = ((left+right)/2, (top+bottom)/2)
    occupied = sum(area(f['image']) for f in frames)
    for j in range(1, len(frames)):
        f = frames[j]
        if f['role'] == 'hero':
            continue
        prev = frames[:j]
        later = frames[j+1:]
        x, y, w, h = f['box']
        base_box = f['box']
        ix, iy, iw, ih = f['image']
        deltas = (0, 9, 18, 30, 43) if variant%2 else (0, 8, 16, 28, 40)
        choices = []
        for dx in (-deltas[-1], -deltas[3], -deltas[2], -deltas[1], *deltas):
            for dy in (0, -deltas[1], -deltas[2], -deltas[3], -deltas[-1], deltas[2]):
                pos = (x+dx, y+dy, w, h)
                if pos[0] < left-8 or pos[0]+w > right+8 or pos[1] < top or pos[1]+h > bottom+5:
                    continue
                if any(area(intersection(pos, g)) for gs in guards[:j] for g in gs):
                    continue
                shifted = [(gx+dx, gy+dy, gw, gh) for gx, gy, gw, gh in guards[j]]
                if any(area(intersection(o['box'], g)) for o in later for g in shifted):
                    continue
                # Preserve member label strips and cap inter-frame overlap.
                overlaps = [area(intersection(pos, o['box']))/min(area(pos), area(o['box'])) for o in prev]
                future = [area(intersection(pos, o['box']))/min(area(pos), area(o['box'])) for o in later]
                if max(overlaps+future, default=0) > .22:
                    continue
                if any(area(intersection(pos, (o['box'][0]+o['edge'], o['box'][1]+o['box'][3]-o['foot'],
                                                min(130, o['box'][2]-2*o['edge']), o['foot'])))
                       for o in prev):
                    continue
                if any(area(intersection((pos[0]+f['edge'], pos[1]+h-f['foot'],
                                          min(130, w-2*f['edge']), f['foot']), o['box'])) for o in later):
                    continue
                rhythm = max((max(0, 1-abs(r-.135)/.135) for r in overlaps), default=0)
                cx = sum((a['image'][0]+a['image'][2]/2)*area(a['image']) for a in frames)/occupied
                cy = sum((a['image'][1]+a['image'][3]/2)*area(a['image']) for a in frames)/occupied
                share = area(f['image'])/occupied
                balance = ((cx+dx*share-canvas_center[0])/WIDTH)**2 + ((cy+dy*share-canvas_center[1])/(bottom-top))**2
                energy = balance*9 + .0019*(abs(dx)+abs(dy)) - (.22 if variant%4 else .10)*rhythm
                choices.append((energy, abs(dx)+abs(dy), dx, dy, shifted))
        if choices:
            _, _, dx, dy, guards[j] = min(choices)
            f['box'] = (base_box[0]+dx, base_box[1]+dy, w, h)
            f['image'] = (ix+dx, iy+dy, iw, ih)


def sticker_points(kind, box):
    x, y, w, h = box
    normalized = {
        'denim_cloud': [(0,.72),(.08,.48),(.21,.43),(.30,.20),(.55,.13),(.72,.36),(.91,.38),(1,.60),(.91,.85),(.18,.88),(0,.72)],
        'kraft_torn': [(0,.26),(.2,.3),(.40,.2),(.6,.26),(.83,.17),(1,.19),(.94,.8),(.72,.78),(.56,.84),(.31,.73),(.08,.84),(0,.26)],
        'editorial_magazine': [(0,.45),(.68,.45),(.68,.21),(1,.21),(1,.31),(.75,.31),(.75,.54),(0,.54),(0,.45)],
        'film_polaroid': [(0,.2),(1,.2),(1,.8),(0,.8),(0,.2)],
        'dopamine_collage': [(.50,0),(.64,.27),(1,.37),(.75,.62),(.81,1),(.50,.8),(.19,1),(.25,.62),(0,.37),(.36,.27),(.50,0)],
    }[kind]
    return [(round(x+u*w), round(y+v*h)) for u, v in normalized]


def texture_marks(style, palette, width, height):
    ink = blend(palette['paper'], palette['accent'], .12 if style=='denim_cloud' else .23)
    if style == 'denim_cloud':
        return [{'box': (x, y, 5, 1), 'color': ink} for y in range(8, height, 12)
                for x in range(8+(y%2)*3, width, 18) if x+5 < width]
    if style == 'kraft_torn':
        rng = random.Random(90)
        return [{'box': (rng.randrange(width-4), rng.randrange(height-3), rng.randrange(1, 5), 1), 'color': ink}
                for _ in range(height//2)]
    if style == 'editorial_magazine':
        return [{'box': (x, 0, 1, height), 'color': ink} for x in (22, width-23)]
    if style == 'film_polaroid':
        return [{'box': (x, y, 9, 17), 'color': ink} for x in (11, width-20) for y in range(13, height-17, 39)]
    return [{'box': (x, y, 5, 5), 'color': ink} for y in range(10, height-5, 34) for x in range(10+y%7, width-5, 34)]


def make_layout(photos, roles, title, subtitle, style, family, variant, seed, negative=None, perspective=None):
    """A 3:4 page with adaptive staggered photo packing and safe marginal notes."""
    rng=random.Random(seed)
    height=960
    palette=palette_for(photos,style)
    if style=='denim_cloud':
        palette['paper']='#446a93';palette['paperInk']='#fff8e9';palette['accent']='#f9d784'
    if style=='kraft_torn':
        palette['note']='#f7dfa0';palette['ink']=safe_ink('#392b22',palette['note'])
    story={'scene':f'{title} {subtitle}',**(perspective or {})}
    if story.get('name'):
        title=f"{story['name']}的这一页"
        subtitle={'warm':'朋友替我留下的片刻，都想好好收藏。','playful':'今天轮到我当主角，谁都不许抢镜。','quiet':'那些安静的小片刻，我都记在这里。'}.get(story.get('tone'),'跟着我的镜头，再走一遍。')
    from backend.models.plog_retrieval import retrieve
    retrieved=retrieve(photos,style)
    prototype=retrieved[variant%len(retrieved)] if retrieved else None
    roles={**roles, '_prototype':prototype}
    from backend.models.plog_copy_v31 import short_texts
    text=short_texts(photos,roles,title,story,style,palette,variant,text_block,safe_ink)
    # Segmentation precedes packing: transparent margins no longer consume a
    # photo slot or leave tiny floating subjects inside an enormous empty box.
    target_count=max(1,math.ceil(len(photos)*(.45 if style=='dopamine_collage' else .34)))
    if style!='dopamine_collage':target_count=min(target_count,max(1,len(photos)//2))
    target_count=max(target_count,sum(v is True for v in story.get('cutoutOverrides',{}).values()))
    cutouts={}
    role_list=roles.get('roles',[])
    for index in sorted(range(len(photos)),key=lambda i:(story.get('cutoutOverrides',{}).get(photos[i].id) is not True,role_list[i]=='hero' if i<len(role_list) else False,photos[i].face_source!='detector',i)):
        if len(cutouts)>=target_count:break
        override=story.get('cutoutOverrides',{}).get(photos[index].id)
        if override is False:continue
        if override is not True and ((index<len(role_list) and role_list[index]=='hero') or index==roles.get('hero')):continue
        result=foreground_sticker(photos[index])
        if result and result.get('alphaMask') is not None:
            bbox=result['alphaMask'].getbbox()
            if bbox:cutouts[index]=(result,bbox)
    packed_roles={**roles,'_cutouts':cutouts,'_page_version':9,'_density':story.get('density','balanced')}
    from backend.models.plog_compact_packing import pack_photos
    import copy
    unpacked_text=copy.deepcopy(text)
    frames=pack_photos(photos,packed_roles,text,palette,family,style,rng,variant)
    from backend.models.plog_compact_packing import _opaque_center_coverage
    if cutouts and not any(v is True for v in story.get('cutoutOverrides',{}).values()) and _opaque_center_coverage(frames,packed_roles)<.58:
        card_roles={**packed_roles,'_cutouts':{}};card_text=copy.deepcopy(unpacked_text)
        card_frames=pack_photos(photos,card_roles,card_text,palette,family,style,rng,variant)
        if _opaque_center_coverage(card_frames,card_roles)>_opaque_center_coverage(frames,packed_roles):
            frames,text,packed_roles,cutouts=card_frames,card_text,card_roles,{}
    for frame in frames:
        if frame['index'] not in cutouts:continue
        import base64,io
        result,bbox=cutouts[frame['index']];x,y,w,h=frame['box'];inner=(max(1,w-10),max(1,h-10))
        alpha=result['alphaMask'].crop(bbox).resize(inner,Image.Resampling.LANCZOS)
        subject=result.get('subjectImage',photos[frame['index']].image.convert('RGBA').resize(result['alphaMask'].size,Image.Resampling.LANCZOS)).crop(bbox).resize(inner,Image.Resampling.LANCZOS)
        subject.putalpha(alpha)
        alpha_padded=Image.new('L',(w,h));alpha_padded.paste(alpha,(5,5))
        outline=alpha_padded.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(.35))
        sticker=Image.new('RGBA',(w,h),'white');sticker.putalpha(outline);sticker.alpha_composite(subject,(5,5))
        stream=io.BytesIO();sticker.save(stream,format='PNG')
        frame.update(cutoutUrl='data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode(),cutoutBox=frame['box'],whiteBorderPixels=5,foregroundFraction=result['foregroundFraction'],foregroundMethod=result.get('method'),cutoutAdmission=result.get('admission'))
    from backend.models.plog_page_geometry import place_vertical_asides
    place_vertical_asides(frames,text,WIDTH,height,style,palette)
    protected=[g for frame in frames for g in guard_boxes(frame,photos[frame['index']])]
    from backend.models.plog_aesthetic_scorer import rotated_box
    label_areas=[]
    for j,frame in reversed(list(enumerate(frames))):
        photo=photos[frame['index']];label=f"{j+1:02} / {photo.member_name or '朋友'}的镜头"
        size=12;x,y,w,h=frame['box']
        if glyph_metrics(label,size,False,False)[0]+12>w-8:label=f"{j+1:02} · {photo.member_name or '朋友'}"
        if glyph_metrics(label,size,False,False)[0]+12>w-8:size=11
        label_w=round(glyph_metrics(label,size,False,False)[0])+12
        spots=[(x+4,y+h-23,label_w,19),(x+w-label_w-4,y+4,label_w,19),(x+4,y+4,label_w,19),
               (x+w-label_w-4,y+h-23,label_w,19),(x+4,y+h/2-10,label_w,19),(x+w-label_w-4,y+h/2-10,label_w,19)] if label_w<=w-8 else []
        spots=[tuple(round(v) for v in bb) for bb in spots]
        forbidden=protected+label_areas+[text_bounds(t) for t in text]+[bounds(later) for later in frames[j+1:]]
        box=next((bb for bb in spots if not any(area(intersection(rotated_box((bb[0]-5,bb[1],bb[2]+5,bb[3]),frame),g)) for g in forbidden)),None)
        if box:
            box=tuple(round(v) for v in box)
            frame.update(label=label,labelBox=box,labelPoint=(box[0]+6,box[1]+2),labelSize=size)
            _,frame['labelLineArea'],frame['labelInkArea']=glyph_metrics(label,size,False,False)
            label_areas.append(rotated_box((box[0]-5,box[1],box[2]+5,box[3]),frame))
        else:frame['label']=''
    occupied=[text_bounds(t) for t in text]+label_areas
    # Link routing sees all rotated frames, notes and protected regions.
    links=[]
    seen_link_kinds=set()
    obstacles=[bounds(f) for f in frames]+[text_bounds(t) for t in text]
    for edge in roles.get('links',[]):
        if edge['kind'] in seen_link_kinds or len(links)>=2:continue
        a,b=[next(f for f in frames if f['index']==edge[key]) for key in ('from','to')]
        routed=routed_link(a,b,obstacles,WIDTH,height)
        if not routed:continue
        path,points,box=routed
        if box is None:
            midpoint=points[len(points)//2]
            spots=[(x,y,98,24) for x in (24,598) for y in range(196,760,30)]
            spots=[b for b in spots if not any(area(intersection(b,g)) for g in protected+occupied)]
            if spots:box=min(spots,key=lambda b:abs(b[0]-midpoint[0])+abs(b[1]-midpoint[1]))
        if box and any(area(intersection(box,g)) for g in protected):continue
        label=story.get('copyOverrides',{}).get('relation_'+edge['kind']) or RELATION_LABELS[edge['kind']]
        field='relation_'+edge['kind']
        label_width=min(240,round(glyph_metrics(label,14,True,False,'brush')[0])+14)
        if box:
            bx,by,bw,bh=box;box=(max(10,min(WIDTH-label_width-10,bx)),by,label_width,bh)
            if any(area(intersection(box,g)) for g in protected+occupied):box=None
        seen_link_kinds.add(edge['kind'])
        paper_fill='#f7f0dc' if style=='kraft_torn' else palette['paper']
        link_ink=safe_ink(palette['paperInk'],paper_fill)
        links.append(dict(edge,fromId=a['id'],toId=b['id'],path=path,points=points,label=label,box=box,field=field,
                          bare=True,highlight=False,fontFamily='cute' if style in ('denim_cloud','dopamine_collage') else 'longcang',fill=paper_fill,ink=link_ink,
                          lineArea=glyph_metrics(label,15,True,False,'cute')[1],inkArea=glyph_metrics(label,15,True,False,'cute')[2]))
    marks=[]
    for frame in frames:
        x,y,w,h=frame['box'];box=(int(x+w-14),int(y-5),28,10)
        if 15<box[0]<WIDTH-43 and 75<box[1]<height-25 and not any(area(intersection(box,g)) for g in protected+occupied):
            bx,by,bw,bh=box
            marks.append(dict(box=box,points=[(bx,by+2),(bx+5,by),(bx+bw,by+2),(bx+bw-2,by+bh),(bx,by+bh-1)],color=palette['accent'],anchorPhoto=frame['id'],anchorKind='photo_corner'))
        if len(marks)>=4:break
    doodles=[]
    def ink_path(coords,color,line=2):doodles.append({'points':coords,'color':color,'width':line})
    if style=='kraft_torn':
        ink_path([(508,32),(508,72),(516,78),(524,70),(524,30),(518,25),(512,30),(512,65)],'#888c8b',3)
    cue=story['scene']
    if any(term in cue for term in ('咖啡','书店','雨','安静')):
        mood='quiet';motifs=('cloud','rain','paw','frame')
    elif any(term in cue for term in ('美食','夜市','早午餐','探店','吃','晚餐','面包')):
        mood='food';motifs=('steam','heart','bear','arrow')
    elif len({p.member for p in photos if p.member})>=2:
        mood='gathering';motifs=('star','ribbon','bubble','heart')
    else:
        mood='warm';motifs=('steam','heart','bear','arrow')
    if any(edge['kind']=='bts' for edge in roles.get('links',[])):motifs=(*motifs[:3],'camera','arrow')
    shapes={
      'steam':[(8,32),(14,24),(8,16),(14,6)],'heart':[(20,12),(12,5),(4,10),(5,19),(20,33),(35,18),(34,9),(28,5),(20,12)],
      'bear':[(7,13),(3,6),(10,2),(15,7),(26,7),(31,2),(38,6),(34,14),(36,26),(27,34),(13,34),(5,25),(7,13)],
      'arrow':[(3,30),(9,15),(24,7),(35,7),(28,1),(35,7),(29,14)],
      'star':[(20,2),(24,14),(37,18),(25,23),(20,37),(15,23),(2,18),(15,14),(20,2)],
      'ribbon':[(2,3),(10,18),(18,4),(24,19),(35,3)],
      'bubble':[(3,3),(35,3),(35,25),(18,25),(9,35),(10,25),(3,25),(3,3)],
      'cloud':[(4,25),(1,18),(8,12),(14,13),(16,4),(25,2),(31,10),(36,12),(39,20),(33,26),(4,25)],
      'rain':[(8,3),(3,14),(10,16),(12,11),(8,3),(27,20),(22,32),(29,34),(31,29),(27,20)],
      'paw':[(9,15),(4,8),(8,4),(13,8),(17,1),(23,2),(25,9),(31,5),(36,9),(32,16),(25,20),(31,29),(25,35),(14,35),(9,28),(13,21),(9,15)],
      'frame':[(1,12),(1,1),(12,1),(27,1),(38,1),(38,12),(38,27),(38,38),(27,38),(12,38),(1,38),(1,27)],
      'camera':[(2,10),(12,10),(15,4),(25,4),(28,10),(38,10),(38,32),(2,32),(2,10),(20,13),(13,17),(13,25),(20,29),(27,25),(27,17),(20,13)],
    }
    doodle_groups=[]
    pockets=[(int(f['box'][0]+f['box'][2]-18),int(f['box'][1]-18)) for f in frames]+[(320,78),(180,890),(500,890)]
    pockets += [(x,y) for x,y in ((320,80),(320,890),(180,840),(500,840),(190,400),(490,400))]
    used_doodle_boxes=[]
    for motif in motifs:
        spot=next(((x,y) for x,y in pockets if 15<=x<=WIDTH-55 and 75<=y<=height-50 and not any(area(intersection((x,y,40,40),b)) for b in protected+occupied+used_doodle_boxes)),None)
        if spot is None:continue
        x,y=spot;box=(x,y,40,40);used_doodle_boxes.append(box)
        line={'points':[(x+px,y+py) for px,py in shapes[motif]],'color':palette['paperInk'] if style!='kraft_torn' else '#6e4737','width':2}
        doodles.append(line);doodle_groups.append({'motif':motif,'box':box,'mood':mood})
    doodles=[d for d in doodles if not any(area(intersection((min(x for x,y in d['points'])-3,min(y for x,y in d['points'])-3,max(x for x,y in d['points'])-min(x for x,y in d['points'])+6,max(y for x,y in d['points'])-min(y for x,y in d['points'])+6),g)) for g in protected)]
    if negative=='covered':
        guard=guard_boxes(frames[0],photos[frames[0]['index']])[0]
        box=tuple(round(n) for n in guard)
        marks.append(dict(box=box,points=sticker_points(style,box),color=palette['accent']))
    elif negative=='unreadable':
        for block in text:block['ink']=blend(block['fill'],block['ink'],.03)
    elif negative=='clash':
        palette['paper']='#ff28c4';palette['accent']='#74fe15'
    elif negative=='grid':
        columns=math.ceil(math.sqrt(len(frames)));rows=math.ceil(len(frames)/columns)
        for i,frame in enumerate(frames):
            x=40+(i%columns)*640/columns;y=120+(i//columns)*650/rows
            box=(round(x),round(y),round(610/columns),round(610/rows))
            frame.update(box=box,image=box,rotation=0,edge=0,radius=0);frame.pop('cutoutUrl',None)
    elif negative=='fullbar':
        for block in text:
            if not block['vertical']:block.update(box=(20,block['box'][1],680,block['box'][3]),bare=False)
    elif negative=='framedtext':
        for block in text:block['bare']=False
        for frame in frames:
            x,y,w,h=frame['box'];frame.update(box=(x-12,y-12,w+24,h+24),edge=12)
    elif negative=='sparse':
        text=[t for t in text if t['kind']=='title' or t['vertical']]
    elif negative=='nocutout':
        for frame in frames:
            frame.pop('cutoutUrl',None);frame.pop('cutoutBox',None);frame['image']=frame['box']
    from backend.models.plog_v31_annotations import add_annotations
    add_annotations(frames,text,marks,doodles,doodle_groups,protected,story,style,palette,variant,text_block,safe_ink,photos=photos)
    from backend.models.plog_materials import decorate
    result=dict(id=f'{style}-{family}-{variant}',style=style,family=family,width=WIDTH,height=height,palette=palette,
                photos=frames,texts=text,links=links,stickers=marks,negative=negative,pageVersion=9,skeleton=frames[0]['skeleton'],doodles=doodles,mood=mood,doodleGroups=doodle_groups)
    result['densityPolicy']={'name':story.get('density','balanced'),**__import__('backend.models.plog_copy_v31',fromlist=['POLICIES']).POLICIES.get(story.get('density','balanced'),__import__('backend.models.plog_copy_v31',fromlist=['POLICIES']).POLICIES['balanced'])}
    result['packingDiagnostics']=packed_roles.get('_bsp_diagnostics')
    result['cutoutAdmission']={p.id:getattr(p,'_cutout_checks',[]) for p in photos}
    result['retrieval']={'selectedPrototype':prototype['id'] if prototype else None,'sourceId':prototype['sourceId'] if prototype else None,'top3':[{'id':r['id'],'distance':r['retrievalDistance']} for r in retrieved],'split':'train'}
    result['skeleton']=prototype['id'] if prototype else result['skeleton']
    result['userIntent']=story.get('userIntent','')
    signature=json.dumps({'photos':[(f['id'],f['box'],f['rotation']) for f in frames],'texts':[(t['text'],t['box'],t.get('fontFamily')) for t in text],'density':story.get('density','balanced')},ensure_ascii=False,sort_keys=True)
    result['id']+='-'+hashlib.sha256(signature.encode()).hexdigest()[:10]
    return decorate(result)


def rectangle(draw, b, color):
    x, y, w, h = b
    if w > 0 and h > 0:
        draw.rectangle((x, y, x+w-1, y+h-1), fill=color)


def render_layout(layout, photos, scale=1):
    # Scale after compositing so browser coordinates, scored pixels and export align.
    w, h = layout['width'], layout['height']
    palette, style = layout['palette'], layout['style']
    from backend.models.plog_materials import decode,place
    material=layout.get('material')
    img = decode(material['backgroundUrl']).convert('RGB') if material else Image.new('RGB', (w, h), palette['paper'])
    draw = ImageDraw.Draw(img)
    for mark in ([] if material else texture_marks(style, palette, w, h)):
        rectangle(draw, mark['box'], mark['color'])
    if style=='kraft_torn' and not material:
        edge=[(24+i,17+(i//13%2)*5) for i in range(0,w-48,13)]
        edge += [(w-24,22+i) for i in range(0,h-44,13)]
        edge += [(w-24-i,h-18-(i//13%2)*5) for i in range(0,w-48,13)]
        edge += [(24, h-22-i) for i in range(0,h-44,13)]
        draw.polygon(edge,fill='#f7f0dc')
    for frame in layout['photos']:
        x,y,fw,fh=frame['box']
        if frame.get('physicalShadow'):place(img,frame['physicalShadow'],frame['rotation'],(x+fw/2,y+fh/2))
        layer=Image.new('RGBA',(fw,fh))
        shape=Image.new('L',(fw,fh))
        sd=ImageDraw.Draw(shape)
        if frame['shape']=='circle':
            cx,cy,r=frame['circle']
            sd.ellipse((cx-r-x,cy-r-y,cx+r-x,cy+r-y),fill=255)
            ly=frame['labelPoint'][1]-y
            sd.rounded_rectangle((5,ly-5,fw-6,min(fh-1,ly+frame['labelSize']+6)),radius=8,fill=255)
        else:
            sd.rounded_rectangle((0,0,fw-1,fh-1),radius=frame['radius'],fill=255)
        ImageDraw.Draw(layer).rectangle((0,0,fw-1,fh-1),fill=frame['fill'])
        ix,iy,iw,ih=frame.get('cutoutBox',frame['image']) if frame.get('cutoutUrl') else frame['image']
        cutout=bool(frame.get('cutoutUrl'))
        if cutout:
            import base64,io
            src=Image.open(io.BytesIO(base64.b64decode(frame['cutoutUrl'].split(',',1)[1]))).convert('RGBA').resize((iw,ih),Image.Resampling.LANCZOS)
        else:src=photos[frame['index']].image.resize((iw,ih),Image.Resampling.LANCZOS)
        if cutout:
            layer=Image.new('RGBA',(fw,fh));layer.paste(src,(ix-x,iy-y))
        else:
            layer.paste(src,(ix-x,iy-y))
        ld=ImageDraw.Draw(layer)
        lx,ly=frame['labelPoint']
        if frame.get('labelBox'):
            bx,by,bw,bh=frame['labelBox'];rectangle(ld,(bx-x,by-y,bw,bh),frame['fill'])
        rectangle(ld,(lx-x-10,ly-y+5,5,5),frame['memberColor'])
        ld.text((lx-x,ly-y),frame['label'],font=font(frame['labelSize'],True),
                fill=frame['labelInk'],anchor='lt')
        if not cutout: layer.putalpha(shape)
        elif not material:
            shadow=Image.new('RGBA',layer.size,'#101b3040');shadow.putalpha(layer.getchannel('A').filter(ImageFilter.GaussianBlur(5)).point(lambda a:int(a*.20)))
            shadow.alpha_composite(layer);layer=shadow
        if frame.get('edgeHighlight'):
            ld.line([(0,fh-1),(0,0),(fw-1,0)],fill='#fffdf1a0',width=1)
            ld.arc((fw-16,fh-9,fw+2,fh+2),0,110,fill='#fffdf19a',width=1)
        if frame['rotation']:
            # A padded square preserves the frame's geometric center through raster rotation.
            size=int(math.ceil(math.hypot(fw,fh)))+4
            padded=Image.new('RGBA',(size,size))
            px,py=(size-fw)//2,(size-fh)//2
            padded.paste(layer,(px,py))
            layer=padded.rotate(-frame['rotation'],resample=Image.Resampling.BICUBIC,
                                center=(px+fw/2,py+fh/2))
            x,y=x-px,y-py
        img.paste(layer,(x,y),layer)
    for t in layout['texts']:
        x, y, bw, bh = t['box']
        text_layer=Image.new('RGBA',img.size);td=ImageDraw.Draw(text_layer)
        if t.get('bare'):
            pass
        elif t.get('highlight'):
            td.line([(x+2,y+bh*.52),(x+bw*.45,y+bh*.48),(x+bw-2,y+bh*.50)],fill=t['fill'],width=max(3,round(bh*.92)))
        elif t['carrier']=='cloud':
            if t.get('carrierPoints'):
                td.polygon(t['carrierPoints'],fill=t['fill'])
                td.line(t['carrierPoints']+[t['carrierPoints'][0]],fill=palette['paperInk'],width=2,joint='curve')
            else:td.rounded_rectangle((x,y,x+bw,y+bh),radius=16,fill=t['fill'])
            for ex in (x+bw-25,x+bw-17):
                td.ellipse((ex,y+bh-8,ex+2,y+bh-5),fill=t['ink'])
        elif 'carrierPoints' in t:
            td.polygon(t['carrierPoints'], fill=t['fill'])
        elif t['carrier'] == 'candy':
            td.rounded_rectangle((x, y, x+bw-1, y+bh-1), radius=STYLE[style]['radius'], fill=t['fill'])
        elif t['carrier'] == 'torn':
            points = [(x+i, y+(i//9%2)*3) for i in range(0, bw, 9)]
            points += [(x+bw-1, y), (x+bw-1, y+bh-1)]
            points += [(x+i, y+bh-1-(i//9%2)*3) for i in reversed(range(0, bw, 9))]
            td.polygon(points, fill=t['fill'])
        else:
            rectangle(td, t['box'], t['fill'])
            if t['carrier'] == 'rule':
                rectangle(td, (x, y, bw, 2), palette['accent'])
        for index, line in enumerate(t['lines']):
            td.text((x+t['padding'], y+t['padding']+index*t['lineHeight']), line,
                      font=font(t['size'], t['heavy'], t['serif'],t.get('fontFamily')), fill=t['ink'], anchor='lt')
        if t.get('rotation'):text_layer=text_layer.rotate(-t['rotation'],resample=Image.Resampling.BICUBIC,center=(x+bw/2,y+bh/2))
        img.paste(text_layer,(0,0),text_layer)
    for asset in material['tapes'] if material else []:place(img,asset,multiply=True)
    for asset in material['brushes'] if material else []:place(img,asset)
    for mark in [] if material else layout['stickers']:
        draw.polygon(mark['points'], fill=mark['color'])
    for doodle in [] if material else layout.get('doodles',[]):
        draw.line(doodle['points'],fill=doodle['color'],width=doodle['width'],joint='curve')
    for link in layout['links']:
        path=link['points']
        for j in range(0,len(path)-1,3):
            draw.line(path[j:j+2],fill=palette['accent'],width=2,joint='curve')
        for x,y in (path[0],path[-1]):
            draw.ellipse((x-3,y-3,x+3,y+3),fill=palette['accent'])
        if link['box']:
            x,y,w,h=link['box']
            if link.get('highlight'):draw.line([(x+2,y+h*.52),(x+w-2,y+h*.48)],fill=link['fill'],width=round(h*.92))
            elif not link.get('bare'):draw.rounded_rectangle((x,y,x+w-1,y+h-1),radius=16,fill=link['fill'])
            draw.text((x+w/2,y+h/2),link['label'],font=font(14,True,False,link.get('fontFamily')),fill=link['ink'],anchor='mm')
    return img if scale == 1 else img.resize((round(w*scale), round(h*scale)), Image.Resampling.LANCZOS)


def candidate_pool(photos, roles, title, subtitle, seed=17, perspective=None):
    styles = route_styles(photos)
    # Three independently parameterized layouts per style, with all four structural families in the pool.
    preferred = ('radial', 'offset', 'editorial', 'diptych', 'offset')
    choices = [(style, family, j)
               for style in styles for j, family in enumerate(
                   [preferred[STYLE_NAMES.index(style)]] +
                   [f for f in FAMILIES if f != preferred[STYLE_NAMES.index(style)]][
                       STYLE_NAMES.index(style)%3:]+
                   [f for f in FAMILIES if f != preferred[STYLE_NAMES.index(style)]][
                       :STYLE_NAMES.index(style)%3])]
    selected = [entry for entry in choices if entry[2] < 3]
    return [make_layout(photos, roles, title, subtitle, style, family, variant, seed+97*i,perspective=perspective)
            for i, (style, family, variant) in enumerate(selected)]


def diverse_representatives(ranked):
    """Maximize real scores under a maximum-two repeated-reference constraint.

    This is an output selection constraint, not evidence that the trained policy
    itself learned diversity. Preserve the unconstrained picks in each result.
    """
    from itertools import product
    options=[]
    for style in STYLE_NAMES:
        by_ref={}
        for l in ranked:
            if l['style']==style:
                key=l.get('skeleton',l['family'])
                if key not in by_ref or l['scores']['total']>by_ref[key]['scores']['total']:by_ref[key]=l
        if by_ref:options.append(list(by_ref.values()))
    if not options:return []
    from collections import Counter
    best=None;best_score=-float('inf')
    for rows in product(*options):
        if max(Counter(l.get('skeleton',l['family']) for l in rows).values())>2:continue
        score=sum(l['scores']['total'] for l in rows)
        if score>best_score:best,best_score=rows,score
    if best is None:best=tuple(max(o,key=lambda l:l['scores']['total']) for o in options)
    raw={o[0]['style']:max(o,key=lambda l:l['scores']['total'])['skeleton'] for o in options}
    for l in best:l['selectionPolicy']={'type':'score maximization with at most two uses of one reference per multi-style set','unconstrainedStyleWinners':raw,'scoresModified':False}
    return sorted(best,key=lambda l:l['scores']['total'],reverse=True)


def select_best(ranked, limit=4):
    return diverse_representatives(ranked)[:limit]


def generate(photos, roles, title, subtitle, critic=None, seed=17, perspective=None):
    layouts = candidate_pool(photos, roles, title, subtitle, seed,perspective)
    renders = []
    for layout in layouts:
        layout['scores'] = score_layout(layout, photos)
        renders.append(render_layout(layout, photos))
    from backend.models.plog_learned_refinement import refine_candidates
    extra,extra_renders=refine_candidates(layouts,renders,photos,critic,render_layout)
    layouts.extend(extra);renders.extend(extra_renders)
    ranked = rank_layouts(layouts, renders, critic)
    valid = [l for l in ranked if not l['scores']['rejected']
             and l['scores']['maxProtectedRegionOcclusion'] == 0 and l['scores']['minimumContrast'] >= 4.5]
    # Enforce the requested presentation band before learned ranking within
    # each style. Scores remain untouched; sparse drafts stay in training data.
    eligible=[]
    for style in STYLE_NAMES:
        choices=[l for l in valid if l['style']==style]
        target=[l for l in choices if .58<=l['scores']['journalPrior']['photoCoverageRate']<=.66
                and l.get('densityPolicy',{}).get('target',[.10,.20])[0]<=l['scores']['textDensity']<=l.get('densityPolicy',{}).get('target',[.10,.20])[1]]
        eligible.extend(target or choices)
    valid=sorted(eligible,key=lambda l:l['scores']['total'],reverse=True)
    reps=diverse_representatives(valid);selected={l['id'] for l in reps}
    valid=reps+[l for l in valid if l['id'] not in selected]
    return valid, {l['id']: render for l, render in zip(layouts, renders)}
