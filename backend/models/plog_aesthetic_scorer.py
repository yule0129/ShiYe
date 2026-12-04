"""Transparent design scores and a visual preference critic for rendered candidates."""
from __future__ import annotations

from pathlib import Path

import math

import numpy as np
import torch
from torch import nn

from backend.models.photo_analyzer import rgb_lab

SCORE_KEYS = ('composition', 'color', 'typography', 'story')
STYLE_NAMES = ('denim_cloud', 'kraft_torn', 'editorial_magazine', 'film_polaroid', 'dopamine_collage')
FAMILIES = ('radial', 'offset', 'editorial', 'diptych')
CARRIERS = ('cloud', 'torn', 'rule', 'film', 'candy')
SCORE_MAXIMA = np.array([30, 20, 30, 20], dtype=np.float32)
VISUAL_SIZE = (128, 256)
FEATURE_VERSION = 7


def area(box):
    return max(0, box[2]) * max(0, box[3])


def intersection(a, b):
    x, y = max(a[0], b[0]), max(a[1], b[1])
    return x, y, max(0, min(a[0]+a[2], b[0]+b[2])-x), max(0, min(a[1]+a[3], b[1]+b[3])-y)


def union_area(boxes):
    edges = sorted({x for x, _, w, _ in boxes for x in (x, x+w)})
    output = 0.
    for left, right in zip(edges, edges[1:]):
        spans = sorted((y, y+h) for x, y, w, h in boxes if x < right and x+w > left)
        end = float('-inf')
        for low, high in spans:
            output += (right-left) * max(0, high-max(low, end))
            end = max(end, high)
    return output


def rotated_box(box, frame):
    angle = math.radians(frame.get('rotation', 0))
    if not angle:
        return box
    x,y,w,h = box
    fx,fy,fw,fh = frame['box']
    cx,cy = fx+fw/2,fy+fh/2
    c,s = math.cos(angle),math.sin(angle)
    corners = [(cx+(a-cx)*c-(b-cy)*s,cy+(a-cx)*s+(b-cy)*c)
               for a,b in ((x,y),(x+w,y),(x+w,y+h),(x,y+h))]
    xs,ys = zip(*corners)
    return (min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys))


def bounds(frame):
    return rotated_box(frame['box'],frame)


def guard_boxes(frame, photo):
    x, y, w, h = frame['image']
    regions=[(x+fx*w,y+fy*h,fw*w,fh*h) for fx,fy,fw,fh in photo.faces]
    if frame.get('sourceCrop') and photo.face_source!='detector':
        # A saliency fallback outside the cropped sticker is not visible.
        # Actual YuNet face boxes are never reduced by this clipping.
        regions=[intersection(box,frame['box']) for box in regions]
    return [rotated_box(box,frame) for box in regions if area(box)>0]


def frame_polygons(frame):
    """Approximate the rounded paths with convex contours for overlap scoring."""
    x,y,w,h=frame['box']
    theta=math.radians(frame.get('rotation',0))
    rotation=complex(math.cos(theta),math.sin(theta))
    center=complex(x+w/2,y+h/2)

    def rounded(left,top,width,height,radius):
        if not radius:
            return [(left,top),(left+width,top),(left+width,top+height),(left,top+height)]
        r=min(radius,width/2,height/2)
        pivots=((left+width-r,top+r),(left+width-r,top+height-r),
                (left+r,top+height-r),(left+r,top+r))
        return [(cx+r*math.cos(t),cy+r*math.sin(t))
                for j,(cx,cy) in enumerate(pivots) for t in np.linspace((j-1)*math.pi/2,j*math.pi/2,5)]

    if frame.get('shape')=='circle':
        cx,cy,r=frame['circle']
        disc=[(cx+r*math.cos(t),cy+r*math.sin(t)) for t in np.linspace(0,2*math.pi,32,endpoint=False)]
        ly=frame['labelPoint'][1]
        badge=rounded(x+5,ly-5,w-10,min(y+h-ly+4,frame['labelSize']+11),8)
        contours=(disc,badge)
    else:
        contours=(rounded(x,y,w,h,frame.get('radius',0)),)
    result=[]
    for contour in contours:
        p=[center+(complex(px,py)-center)*rotation for px,py in contour]
        result.append(np.array([(u.real,u.imag) for u in p],dtype=np.float32))
    return result


def visible_overlap(a,b):
    if not area(intersection(bounds(a),bounds(b))):
        return 0.
    try:
        import cv2
    except ImportError:
        return area(intersection(a['box'],b['box']))/min(area(a['box']),area(b['box']))
    aa,bb=frame_polygons(a),frame_polygons(b)
    denom=min(sum(cv2.contourArea(p) for p in contours) for contours in (aa,bb))
    crossing=sum(max(0.,cv2.intersectConvexConvex(p,q)[0]) for p in aa for q in bb)
    return crossing/max(1.,denom)


def rgb(color):
    return tuple(int(color[i:i+2], 16) for i in (1, 3, 5))


def contrast(a, b):
    channels = np.array([rgb(a), rgb(b)]) / 255
    linear = np.where(channels <= .04045, channels/12.92, ((channels+.055)/1.055)**2.4)
    l1, l2 = sorted(linear @ np.array([.2126, .7152, .0722]))
    return float((l2+.05)/(l1+.05))


def plateau(value, lower, upper, falloff):
    return max(0., 1 - max(0., lower-value, value-upper)/falloff)


def score_layout(layout, photos):
    width, height = layout['width'], layout['height']
    canvas = (0, 0, width, height)
    frames, texts, marks = layout['photos'], layout['texts'], layout['stickers']
    capsules=[link for link in layout['links'] if link.get('box')]
    from backend.models.plog_page_geometry import text_bounds
    note_boxes=[text_bounds(t) for t in texts]+[link['box'] for link in capsules]
    doodle_boxes=[d['box'] for d in layout.get('doodleGroups',[])]
    content = [bounds(f) for f in frames] + note_boxes + [s['box'] for s in marks] + doodle_boxes
    guard_area = occluded = max_iou = max_face_fraction = 0.
    detections = 0
    label_boxes=[rotated_box(f['labelBox'],f) for f in frames if f.get('label') and f.get('labelBox')]
    for index, frame in enumerate(frames):
        photo = photos[frame['index']]
        detections += len(photo.faces) if photo.face_source == 'detector' else 0
        overlays = [bounds(f) for f in frames[index+1:]] + note_boxes + [s['box'] for s in marks] + doodle_boxes + label_boxes
        for guard in guard_boxes(frame, photo):
            guard_area += area(guard)
            covered = [intersection(guard, box) for box in overlays]
            union = union_area([b for b in covered if area(b)])
            occluded += union
            max_face_fraction = max(max_face_fraction, union / max(1e-8, area(guard)))
            for box, overlap in zip(overlays, covered):
                max_iou = max(max_iou, area(overlap) / max(1e-8, area(box)+area(guard)-area(overlap)))
    outside = sum(area(b)-area(intersection(b, canvas)) for b in content) / max(1, sum(map(area, content)))
    hero = next(f for f in frames if f['role'] == 'hero')
    hero_index = frames.index(hero)
    hero_cover = union_area([b for f in frames[hero_index+1:]
                            if area(b := intersection(bounds(hero), bounds(f)))]) / area(hero['box'])
    useful_overlaps = []
    for i, frame in enumerate(frames):
        for other in frames[i+1:]:
            ratio = visible_overlap(frame, other)
            if ratio > 0:
                useful_overlaps.append(ratio)

    weights = np.array([area(f['box'])*(1+.35*(f['role']=='hero')) for f in frames])
    cx, cy = np.average([(x+w/2, y+h/2) for x, y, w, h in (f['box'] for f in frames)], axis=0, weights=weights)
    balance = float(np.hypot(cx/width-.5, cy/height-.5))
    whitespace = 1 - union_area([intersection(b, canvas) for b in content]) / (width*height)
    rhythm = (sum(plateau(r, .08, .22, .17) for r in useful_overlaps) / max(2, len(useful_overlaps))
              * plateau(len(useful_overlaps), 2, 4, 5))
    useful_count = sum(.08 <= r <= .22 for r in useful_overlaps)
    variation = sum(abs(f.get('rotation',0)) >= 3 or f.get('shape','rect') != 'rect' for f in frames)
    if len(frames) >= 5 and (useful_count < 2 or variation < 2):
        rhythm = min(.4,rhythm)
    composition = 10*plateau(balance, 0, .045, .29) + 10*rhythm + 10*plateau(whitespace, .18, .35, .4)

    palette = layout['palette']
    accent_lab = rgb_lab(rgb(palette['accent']))
    photo_deltas = [min(np.linalg.norm(accent_lab-rgb_lab(c)) for c, _ in p.colors[:3]) for p in photos]
    palette_score = 10*plateau(float(np.median(photo_deltas)), 8, 38, 48)
    # Measure photo pixels under bare type, rather than trusting missing metadata.
    for t in texts:
        if not t.get('bare'):continue
        measured=[];backgrounds=[]
        for f in frames:
            overlap=intersection(t['box'],bounds(f))
            if not area(overlap):continue
            ix,iy,iw,ih=f['image'];x,y,bw,bh=overlap
            source=photos[f['index']].image
            x1=max(0,int((x-ix)*source.width/max(1,iw)));y1=max(0,int((y-iy)*source.height/max(1,ih)))
            x2=min(source.width,int((x+bw-ix)*source.width/max(1,iw)));y2=min(source.height,int((y+bh-iy)*source.height/max(1,ih)))
            if x2<=x1 or y2<=y1:continue
            region=np.asarray(source.crop((x1,y1,x2,y2)).resize((24,24)),dtype=np.float32)/255
            measured.append(float(np.var(region@np.array([.2126,.7152,.0722]))))
            backgrounds.append('#'+''.join(f'{int(v):02x}' for v in np.mean(region,axis=(0,1))*255))
        t['measuredPhotoBackground']=bool(backgrounds)
        t['measuredVariance']=max(measured,default=0.)
        if backgrounds:t['measuredContrast']=min(contrast(t['ink'],c) for c in backgrounds)
    contrasts = [t['measuredContrast'] if t.get('bare') and t.get('measuredPhotoBackground') else contrast(t['ink'], ('#f7f0dc' if layout['style']=='kraft_torn' else palette['paper']) if t.get('bare') else t['fill']) if t['fill'] else t['measuredContrast'] for t in texts]
    variances = [0. if t['fill'] else t['measuredVariance'] for t in texts]
    readability = 10*float(np.mean([min(1, c/4.5) * (1-min(1, 4*v)) for c, v in zip(contrasts, variances)]))
    label_contrasts = [contrast(frame['labelInk'], frame['fill']) for frame in frames if frame.get('label')]
    label_contrasts.extend(contrast(link['ink'],link['fill']) for link in capsules)
    consistency = 5*float(np.mean([t['carrier'] == CARRIERS[STYLE_NAMES.index(layout['style'])] for t in texts]))
    color = palette_score + readability + consistency

    density = (sum(t['lineArea'] for t in [*texts,*capsules])+sum(f['labelLineArea'] for f in frames))/(width*height)
    ink_density = (sum(t['inkArea'] for t in [*texts,*capsules])+sum(f['labelInkArea'] for f in frames))/(width*height)
    sizes = len({t['size'] for t in texts})
    narrow = min(t['box'][2] for t in texts)
    wide = max(t['box'][2] for t in texts)
    vertical = any(t['vertical'] for t in texts)
    clear_marks = sum(not any(area(intersection(s['box'], b)) for b in content[:-len(marks)]) for s in marks)
    typography = (7*plateau(density, .14, .26, .16) + 2*min(1, sizes/3)
                  + 4*min(1, (1-narrow/wide)/.55) + 3*vertical
                  + 4*clear_marks/max(1, len(marks)))

    if density < .10:
        typography = min(10., typography)
    # The requested journal priors are measurements of real layers, not ratings
    # copied from references. OCR and glyph area have distinct definitions.
    note_layers=[t for t in texts if t['kind'] in ('note','subtitle') and not t['vertical']]
    counts=[sum(len(line.replace(' ','')) for line in t['lines']) for t in note_layers]
    note_ok=sum(15<=n<=50 and 3<=len(t['lines'])<=7 for n,t in zip(counts,note_layers))
    width_violations=sum(t['box'][2]>.38*width for t in texts)
    cutout_frames=[f for f in frames if f.get('cutoutUrl')]
    cutout_fraction=len(cutout_frames)/max(1,len(frames))
    boundary_crossings=len({tuple(sorted((f['id'],other['id']))) for f in cutout_frames for other in frames if other is not f and 0<visible_overlap(f,other)<.5})
    decor_occlusion=sum(area(intersection(b,t))>0 for b in [s['box'] for s in marks]+doodle_boxes for t in note_boxes)
    doodle_count=len(layout.get('doodleGroups',[]))
    if layout.get('pageVersion',0)>=6:
        density_factor=plateau(density,.14,.25,.14)
        typography*=.35+.65*density_factor
        if width_violations:typography=min(8.,typography)
        if not 4<=len(texts)<=7 or note_ok<3:typography=min(10.,typography)
        if decor_occlusion:typography=max(0.,typography-min(4.,decor_occlusion))
    if layout.get('pageVersion',0)>=6:
        composition=max(0.,composition-3*(not .30<=cutout_fraction<=.50)-2*(len(frames)>=6 and boundary_crossings<3))
        color=max(0.,color-2*(not 3<=doodle_count<=5))
    journal_prior={'textBlockCount':len(texts),'noteCharacterCounts':counts,
                   'validNarrowNoteCount':note_ok,'wideTextBlockCount':width_violations,
                   'glyphAreaRate':density,'doodleCount':doodle_count,'mood':layout.get('mood'),
                   'cutoutFraction':cutout_fraction,'cutoutBoundaryCrossings':int(boundary_crossings),
                   'decorationTextIntersections':int(decor_occlusion),
                   'cutoutTargetMet':.30<=cutout_fraction<=.50,
                   'doodleTargetMet':3<=doodle_count<=5,
                   'densityTargetMet':.14<=density<=.25}
    member_count = len({p.member for p in photos if p.member})
    paired = max((link['confidence'] for link in layout['links']), default=0.)
    hero_ratio = area(hero['box']) / max(area(f['box']) for f in frames if f is not hero)
    story = 10*(member_count >= 2) + 10*min(1, paired/.55) + 5*plateau(hero_ratio, 1.35, 4.2, 1.4)
    if layout.get('pageVersion',0)>=7:
        journal_prior['validNarrowNoteCount']=sum(3<=len(t['lines'])<=12 and all(len(line)<=10 for line in t['lines']) for t in note_layers)
        bare_fraction=sum(bool(t.get('bare')) or (t['vertical'] and t['box'][2]<width*.06) for t in texts)/max(1,len(texts))
        thick_frames=sum(f.get('edge',0)>5 for f in frames)
        micro_rotations=sum(3<=abs(f.get('rotation',0))<=6 for f in frames)/max(1,len(frames))
        overlap_quality=sum(plateau(r,.10,.22,.18) for r in useful_overlaps)/max(2,len(useful_overlaps))
        grid_penalty=float(micro_rotations<.3 or (len(frames)>=5 and useful_count<2))
        spatial=12*max(0.,.55*micro_rotations+.45*overlap_quality-.35*grid_penalty-.1*thick_frames)
        cutout_points=10*plateau(cutout_fraction,.30,.50,.30) if cutout_frames else 0.
        composition=min(30.,spatial+cutout_points+8*min(1.,boundary_crossings/3))
        note_count=len(texts)
        text_shape=min(1.,sum(t['box'][2]<=width*.38 for t in texts)/max(1,note_count))
        typography=max(0.,10*min(1.,bare_fraction/.7)-4*width_violations)
        typography+=12*plateau(density,.14,.26,.14)*(.45+.3*text_shape+.25*vertical)*plateau(note_count,5,7,4)
        typography+=8*plateau(whitespace,.18,.34,.3)
        decor_safe=1-min(1.,decor_occlusion/max(1,len(marks)+doodle_count))
        expected={'quiet':{'cloud','rain','paw','frame','camera','arrow'},'food':{'steam','heart','bear','arrow','camera'},
                  'gathering':{'star','ribbon','bubble','heart','camera','arrow'},'warm':{'steam','heart','bear','arrow','camera'}}
        matched=sum(d['motif'] in expected.get(layout.get('mood'),set()) for d in layout.get('doodleGroups',[]))/max(1,doodle_count)
        color=7*plateau(doodle_count,3,5,4)*matched+6*decor_safe+7*plateau(float(np.median(photo_deltas)),8,38,48)
        copies=[t['text'].strip() for t in texts if t['kind'] in ('note','subtitle')]
        unique=len(set(copies))==len(copies)
        links_safe=all(not any(area(intersection((x-1,y-1,2,2),guard)) for guard in
                              [g for f in frames for g in guard_boxes(f,photos[f['index']])]
                              for x,y in link['points'][2:-2]) for link in layout['links'])
        story=8*(member_count>=2 and unique)+7*(bool(layout['links']) and links_safe)+5*plateau(hero_ratio,1.2,4.2,1.4)
        journal_prior.update(bareTextFraction=bare_fraction,uniqueCopy=unique,gridPenalty=grid_penalty,
                             densityDefinition='sum of rendered glyph-line bounding areas / canvas; inkDensity separately counts nonzero glyph pixels',
                             slotPolicy='photos + 5–7 text parents + one decoration group, at most 16 slots')
    if layout.get('pageVersion',0)>=8:
        from backend.models.plog_photo_coverage import photo_coverage
        from backend.models.plog_page_geometry import KINSOKU_START
        photo_rate,center_rate=photo_coverage(layout)
        notes=[t for t in texts if t['kind']=='note'];lengths=[len(t['text']) for t in notes]
        shortness=float(np.mean([plateau(n,12,28,45) for n in lengths])) if lengths else 0.
        kinsoku=all(not line or line[0] not in KINSOKU_START for t in texts for line in t['lines'] if not t['vertical'])
        wide_notes=sum(t['box'][2]>.38*width for t in notes)
        rhythm_quality=1-grid_penalty if layout['style'] not in ('editorial_magazine','film_polaroid') else plateau(hero_ratio,1.2,4.5,1.5) if layout['style']=='editorial_magazine' else min(1.,len(frames)/4)
        composition=10*plateau(center_rate,.65,.75,.55)+6*plateau(hero_ratio,1.3,4.5,2)+6*plateau(balance,0,.06,.3)+8*max(0,rhythm_quality)
        title_size=max((t['size'] for t in texts if t['kind']=='title'),default=0)
        body_size=max((t['size'] for t in notes),default=1)
        hierarchy=min(1.,max(0.,title_size/body_size-1)/1.2)
        typography=max(0.,12*shortness+8*plateau(density,.08,.14,.12)+5*bare_fraction+3*hierarchy+2*kinsoku-4*wide_notes)
        white_fraction=sum(bool(f.get('cutoutUrl')) and f.get('whiteBorderPixels',0)>=4 for f in frames)/max(1,len(frames))
        cutout_ideal=(.4,.7) if layout['style']=='dopamine_collage' else (.3,.5)
        color=7*plateau(float(np.median(photo_deltas)),8,38,48)+5*plateau(doodle_count,3,5,4)*matched+5*plateau(white_fraction,*cutout_ideal,.4)+3*decor_safe
        journal_prior.update(noteCharacterCounts=lengths,shortCopyRatio=shortness,kinsokuPassed=kinsoku,wideTextBlockCount=wide_notes,
                             densityTargetMet=.08<=density<=.14,photoCoverageRate=photo_rate,centralPhotoCoverageRate=center_rate,
                             centralRegionNormalized=[.05,.12,.95,.90],coverageMeasurement='quarter-resolution opaque photo union, alpha-aware',
                             photoCoverageTargetMet=.65<=center_rate<=.75,skeleton=layout.get('skeleton',frames[0].get('skeleton')))
    if layout.get('pageVersion',0)>=9:
        from backend.models.plog_photo_coverage import layout_whitespace
        whitespace=layout_whitespace(layout)
        journal_prior['whitespaceDefinition']='Quarter-resolution union of actual card/cutout opacity plus conservative type/decor corridors. Transparent matte margins count as paper.'
        target=layout.get('densityPolicy',{}).get('target',[.13,.16])
        copies=[t['text'].strip() for t in texts if t['kind']=='note']
        import re
        endings=[re.split('[。！？]',v.rstrip('。！？'))[-1] for v in copies]
        unique=len(endings)==len(set(endings)) and len(copies)==len(set(copies))
        composition=10*plateau(photo_rate,.58,.66,.35)+6*plateau(hero_ratio,1.3,4.5,2)+6*plateau(balance,0,.06,.3)+4*max(0,rhythm_quality)+4*plateau(whitespace,.15,.22,.3)
        typography=12*plateau(density,*target,.12)+7*min(1.,min(contrasts+label_contrasts)/4.5)+5*hierarchy+4*unique+2*kinsoku
        journal_prior.update(densityTarget=target,densityTargetMet=target[0]<=density<=target[1],photoCoverageTargetMet=.58<=photo_rate<=.66,uniqueCopyEndings=unique,whitespaceTargetMet=.15<=whitespace<=.22,noteFontSizes=[t['size'] for t in notes])
    dimensions = dict(zip(SCORE_KEYS, map(float, (composition, color, typography, story))))
    hard = [name for failed, name in [(max_iou > .02, 'face_iou'), (outside > .08, 'out_of_bounds'),
                                     (hero_cover > .30, 'hero_overlap'),
                                     (min(contrasts+label_contrasts)<4.5, 'text_contrast'),
                                     (any(t.get('bare') and t.get('measuredVariance',0)>.025 for t in texts), 'bare_text_complex_background')] if failed]
    raw = sum(dimensions.values())
    return {'dimensions': dimensions, 'objective': min(raw, 39.) if hard else raw, 'rawObjective': raw,
            'rejected': bool(hard), 'violations': hard, 'whitespaceRate': whitespace,
            'faceOcclusionRate': occluded/max(1e-8, guard_area), 'maxFaceIoU': max_iou,
            'maxProtectedRegionOcclusion': max_face_fraction, 'detectedFaceCount': detections,
            'outOfBoundsRate': outside, 'heroOverlapRate': hero_cover, 'minimumContrast': min(contrasts+label_contrasts),
            'textDensity': density, 'inkDensity': ink_density, 'typographyLevels': sizes,
            'usefulOverlapCount': useful_count, 'rhythm': rhythm*10, 'variedFrameCount': variation,
            'memberCount': member_count,'journalPrior':journal_prior}


def layout_targets(layout):
    w, h = layout['width'], layout['height']
    target = np.zeros((9, 4), np.float32)
    mask = np.zeros(9, np.float32)
    for frame in layout['photos']:
        target[frame['index']] = np.array(frame['box'])/[w, h, w, h]
        mask[frame['index']] = 1
    return target, mask


class LegacyScrapbookAestheticLayoutNet(nn.Module):
    """Visual encoder with layout, style, carrier, design and pairwise preference heads."""

    def __init__(self, version=FEATURE_VERSION):
        super().__init__()
        self.version = version
        self.encoder = nn.Sequential(
            nn.Conv2d(3, 16, 5, stride=4, padding=2), nn.GroupNorm(4, 16), nn.GELU(),
            nn.Conv2d(16, 32, 3, stride=2, padding=1), nn.GroupNorm(4, 32), nn.GELU(),
            nn.Conv2d(32, 48, 3, stride=2, padding=1), nn.GroupNorm(6, 48), nn.GELU(),
            nn.Conv2d(48, 64, 3, stride=2, padding=1), nn.GroupNorm(8, 64), nn.GELU(),
            nn.AdaptiveAvgPool2d((4, 4)), nn.Flatten(),
            nn.Linear(64*4*4, 96), nn.LayerNorm(96), nn.GELU(),
        )
        self.geometry = nn.Sequential(nn.Linear(9*4+9, 48), nn.GELU())
        self.fuse = nn.Sequential(nn.Linear(96+48, 96), nn.LayerNorm(96), nn.GELU(), nn.Dropout(.12))
        self.layout_head = nn.Linear(96, 9*4)
        self.style_head = nn.Linear(96, len(STYLE_NAMES))
        self.carrier_head = nn.Linear(96, len(CARRIERS))
        self.critic_head = nn.Linear(96, 1)
        self.critic_calibration = None
        self.design_head = nn.Linear(96, 4)
        if version >= 4:
            self.roi_encoder = nn.Sequential(
                nn.Conv2d(3, 12, 3, stride=2, padding=1), nn.GroupNorm(3, 12), nn.GELU(),
                nn.Conv2d(12, 16, 3, stride=2, padding=1), nn.GroupNorm(4, 16), nn.GELU(),
                nn.Conv2d(16, 24, 3, stride=2, padding=1), nn.GroupNorm(6, 24), nn.GELU(),
            )
            self.risk_head = nn.Sequential(nn.Linear(96+48, 64), nn.GELU(), nn.Linear(64, 1))
            self.log_risk_strength = nn.Parameter(torch.tensor(0.7))

    def forward(self, pixels, geometry, mask):
        visual = self.encoder(pixels)
        proposal = self.geometry(torch.cat((geometry.flatten(1), mask), dim=1))
        z = self.fuse(torch.cat((visual, proposal), dim=1))
        quality = self.critic_head(z).squeeze(-1)
        preference = quality
        risk = quality.new_zeros(quality.shape)
        if self.version >= 4:
            spatial = self.roi_encoder(pixels)
            moments = torch.cat((spatial.mean((-1,-2)), spatial.amax((-1,-2))), -1)
            risk = self.risk_head(torch.cat((z,moments),-1)).squeeze(-1)
            preference = quality-self.log_risk_strength.exp().clamp(1,6)*risk.sigmoid()
        return {'layout': self.layout_head(z).reshape(-1, 9, 4).sigmoid(),
                'style': self.style_head(z), 'carrier': self.carrier_head(z),
                'critic': preference, 'quality':quality,'risk':risk, 'design': self.design_head(z).sigmoid()}


def load_critic(checkpoint, device='cpu'):
    if not Path(checkpoint).is_file():
        return None
    weights = torch.load(checkpoint, map_location=device, weights_only=True)
    version = weights.get('feature_version')
    if version not in (3, 4, 5, 6, FEATURE_VERSION):
        return None
    model = (ScrapbookAestheticLayoutNet(version) if version >= 5 else LegacyScrapbookAestheticLayoutNet(version)).to(device)
    model.load_state_dict(weights['model_state_dict'])
    model.critic_calibration = weights.get('critic_calibration')
    model.preference_calibration=weights.get('preference_calibration')
    return model.eval()


def visual_input(image):
    return np.asarray(image.resize(VISUAL_SIZE), dtype=np.uint8).transpose(2, 0, 1).copy()


@torch.inference_mode()
def rank_layouts(layouts, renders, critic):
    learned = [None] * len(layouts)
    if critic is not None:
        device = next(critic.parameters()).device
        targets, masks = zip(*(layout_targets(layout) for layout in layouts))
        pixels = torch.from_numpy(np.stack([visual_input(image) for image in renders])).to(device, torch.float32) / 255
        output = critic(pixels, torch.from_numpy(np.stack(targets)).to(device),
                        torch.from_numpy(np.stack(masks)).to(device))
        if 'elements' in output:
            proposals=output['elements'].cpu().tolist();types=output['elementTypes'].argmax(-1).cpu().tolist()
            for layout,slots,kinds in zip(layouts,proposals,types):
                layout['modelElementProposal']={'slots':slots,'types':kinds,'applied':bool(layout.get('learnedRefinement')),'policy':'Projected proposals are accepted only after face/readability checks and objective comparison.'}
        calibration = critic.critic_calibration
        values = output['critic']
        preference=getattr(critic,'preference_calibration',None)
        learned = (100*torch.sigmoid((values-preference['center'])/(preference['sigma']*preference['T_cal'])) if preference else (values*calibration[0]+calibration[1]).clamp(0,100) if calibration else values.sigmoid().mul(100)).cpu().tolist()
    for layout, preference in zip(layouts, learned):
        scores = layout['scores']
        scores['critic'] = preference
        total = scores['objective'] if preference is None else .70*scores['objective'] + .30*preference
        scores['total'] = min(39., total) if scores['rejected'] else total
    return sorted(layouts, key=lambda item: item['scores']['total'], reverse=True)


from backend.models.plog_layout_net_v2 import ScrapbookAestheticLayoutNetV2 as ScrapbookAestheticLayoutNet


def element_targets(layout):
    """16 parent slots; grouped decoration children remain in the layer JSON."""
    w,h=layout['width'],layout['height'];rows=[];types=[]
    for f in layout['photos']:
        x,y,bw,bh=f['box'];rows.append([(x+bw/2)/w,(y+bh/2)/h,bw/w,bh/h,.5+f.get('rotation',0)/12,bool(f.get('cutoutUrl')),0,0]);types.append(2 if f.get('cutoutUrl') else 1)
    for t in layout['texts']:
        x,y,bw,bh=t['box'];rows.append([(x+bw/2)/w,(y+bh/2)/h,bw/w,bh/h,.5,0,bool(t['vertical']),bool(t.get('bare'))]);types.append(3)
    decor=[s['box'] for s in layout.get('stickers',[])]+[d['box'] for d in layout.get('doodleGroups',[])]
    if decor:
        left=min(b[0] for b in decor);top=min(b[1] for b in decor);right=max(b[0]+b[2] for b in decor);bottom=max(b[1]+b[3] for b in decor)
        rows.append([(left+right)/2/w,(top+bottom)/2/h,(right-left)/w,(bottom-top)/h,.5,0,0,0]);types.append(4)
    if len(rows)>16:raise ValueError('All-element sequence exceeds 16 parent slots')
    target=np.zeros((16,8),np.float32);mask=np.zeros(16,np.float32);labels=np.zeros(16,np.int64)
    target[:len(rows)]=rows;mask[:len(rows)]=1;labels[:len(rows)]=types
    return target,mask,labels
