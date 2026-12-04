"""Render real-photo candidate PNGs and write same-source preference pairs."""
from __future__ import annotations

import argparse
import base64
import copy
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import sys
from functools import lru_cache

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, ImageEnhance, ImageOps
import torch

from backend.models.photo_analyzer import analyze_photo, load_story_model, story_roles
from backend.models.parametric_plog_engine import candidate_pool, make_layout, render_layout
from backend.models.plog_aesthetic_scorer import (
    CARRIERS, SCORE_KEYS, STYLE_NAMES, layout_targets, element_targets, score_layout, visual_input,
)

EVENTS = ROOT / 'dataset/multiview_social_benchmark/events'
EXEMPLARS = ROOT / 'dataset/plog_exemplars_hq'
OUT = ROOT / 'results/plog_candidate_training_v21'
STORY_CKPT = ROOT / 'checkpoints/e2e_ca_event_net.pt'
HELD_OUT = ('val_5k_art_gallery', 'val_5k_night_market', 'val_5k_jazz_stage', 'val_5k_bookstore_cafe')
COLORS = ('#bd5442', '#307d76', '#7656a4')
NAMES = ('同伴甲', '同伴乙', '同伴丙')
SCENES = {
    'market': '市集散步', 'campfire': '篝火入夜', 'bookstore': '书店和咖啡', 'pottery': '泥土的手感',
    'camping': '去露营', 'graduation': '毕业合影', 'jazz': '爵士现场', 'acoustic': '傍晚的演出',
    'birthday': '生日聚会', 'brunch': '周末早午餐', 'gallery': '在展厅慢慢走', 'streetfood': '街头小吃',
    'flower': '花店的一角', 'beach': '沿着海边走', 'coffee': '咖啡时间', 'dinner': '一起吃晚餐',
    'festival': '节日的现场', 'bakery': '面包出炉', 'cooking': '一起下厨', 'painting': '把颜色留在纸上',
    'library': '安静的图书馆', 'boardgame': '桌游这一局', 'ice_cream': '一口冰淇淋', 'lantern': '灯火亮起',
    'hiking': '山路上的片刻', 'wedding': '婚礼这一天', 'park': '公园里的一天', 'cafe': '咖啡馆一隅',
}


def scene_title(event):
    return next((title for token, title in SCENES.items() if token in event), '这一页，大家一起拍')


@lru_cache(maxsize=1200)
def fingerprint(path):
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        sample = np.asarray(image.convert('L').resize((9, 8), Image.Resampling.LANCZOS))
        bits = np.packbits(sample[:, 1:] > sample[:, :-1])
        identity = hashlib.sha256(np.asarray(image.resize((64, 64))).tobytes()).hexdigest()
        brightness = float(np.asarray(image.convert('L').resize((24, 24))).mean()/255)
        return identity, int.from_bytes(bits.tobytes(), 'big'), image.width/image.height, brightness


def files(directory):
    return [p for p in sorted(directory.iterdir()) if p.suffix.lower() in ('.jpg', '.jpeg', '.webp', '.png')]


def nonduplicates(paths, excluded=()):
    seen = list(excluded)
    keep = []
    for path in paths:
        try:
            identity, phash, ratio, _ = fingerprint(path)
        except (OSError, ValueError):
            continue
        if any(identity == h or ((phash^d).bit_count() <= 4 and abs(ratio/r-1) < .15) for h, d, r, _ in seen):
            continue
        seen.append(fingerprint(path))
        keep.append(path)
    return keep


@lru_cache(maxsize=192)
def _read_photo(path):
    with Image.open(path) as source:
        im = ImageOps.exif_transpose(source).convert('RGB')
        im.thumbnail((1400, 1400))
    return analyze_photo(im, {'id': path.stem})


def load_photos(paths, seed, simulate_members=True):
    from dataclasses import replace
    rng = random.Random(seed)
    offset = rng.randrange(3)
    photos = []
    for i, path in enumerate(paths):
        member = (i+offset)%3
        photos.append(replace(_read_photo(path), id=f'{i}-{path.stem}',
                              member=f'view_{member}' if simulate_members else '',
                              member_name=NAMES[member] if simulate_members else '',
                              member_color=COLORS[member] if simulate_members else ''))
    return photos


def sample_group(paths, count, mode, rng):
    if mode == 'portrait':
        selected = [p for p in paths if fingerprint(p)[2] < .87]
    elif mode == 'landscape':
        selected = [p for p in paths if fingerprint(p)[2] > 1.15]
    elif mode == 'dark':
        selected = sorted(paths, key=lambda p: fingerprint(p)[3])[:max(count, len(paths)//3)]
    else:
        vertical = [p for p in paths if fingerprint(p)[2] < .87]
        horizontal = [p for p in paths if fingerprint(p)[2] > 1.15]
        if vertical and horizontal and len(paths) >= count:
            chosen = [rng.choice(vertical), rng.choice(horizontal)]
            return chosen+rng.sample([p for p in paths if p not in chosen], count-2)
        selected = paths
    return rng.sample(selected, count) if len(selected) >= count else None


def write_group(folder, split, event, number, paths, model, seed, arrays, metadata, pairs):
    output = folder / split / event / f'{number:03d}'
    if restore_group(output, folder, split, event, paths, arrays, metadata, pairs):
        return
    photos = load_photos(paths, seed, simulate_members=event != 'plog_exemplars')
    roles = story_roles(photos, model)
    title = scene_title(event)
    subtitle = ('同一段时光，留着几个人各自看见的片刻。'
                if event != 'plog_exemplars' else '把散落的纸页和记忆拼在一起。')
    layouts = candidate_pool(photos, roles, title, subtitle, seed)
    for index, variant in enumerate(('covered', 'clash', 'unreadable', 'grid','fullbar','framedtext','sparse','nocutout')):
        template = layouts[(number+index*3)%len(layouts)]
        try:
            negative = make_layout(photos, roles, title, subtitle, template['style'], template['family'],
                                   index, seed+index, negative=variant)
        except ValueError as error:
            print(f'Skipped infeasible negative {event}/{number}/{variant}: {error}',flush=True)
            continue
        negative['id'] += f'-{variant}'
        layouts.append(negative)
    from backend.models.plog_hard_negatives import degrade,HARD_KINDS
    positives=[l for l in layouts if l['negative'] is None]
    for index,kind in enumerate(HARD_KINDS):layouts.append(degrade(positives[(number+index)%len(positives)],photos,kind))
    output = folder / split / event / f'{number:03d}'
    output.mkdir(parents=True, exist_ok=True)
    start = len(metadata)
    layer_records=[]
    for layout in layouts:
        scores = score_layout(layout, photos)
        image = render_layout(layout, photos)
        # Full-size PNGs at 67% scale preserve Chinese glyphs while limiting corpus size.
        image_file = output / (layout['id']+'.png')
        training_raster=image.resize((480, round(image.height*2/3)), Image.Resampling.LANCZOS)
        training_raster.save(image_file, compress_level=2)
        layers=copy.deepcopy(layout)
        from backend.models.plog_aesthetic_scorer import guard_boxes
        layers['protectedBoxes']=[box for frame in layout['photos'] for box in guard_boxes(frame,photos[frame['index']])]
        layers['schemaVersion']=2
        for z,frame in enumerate(layers['photos']):
            frame['zIndex']=z
            frame['layerType']='foreground_sticker' if frame.get('cutoutUrl') else 'photo'
        for frame in layers['photos']:
            uri=frame.pop('cutoutUrl',None)
            if uri:
                filename=f"cutout-{frame['index']}-{hashlib.sha256(uri.encode()).hexdigest()[:12]}.png"
                if not (output/filename).exists():(output/filename).write_bytes(base64.b64decode(uri.split(',',1)[1]))
                frame['cutoutAsset']=filename
        layer_records.append({**layers,'scores':scores,'raster':image_file.name})
        target, mask = layout_targets(layout)
        elements,element_mask,element_types=element_targets(layout)
        arrays.append((visual_input(training_raster), target, mask,
                       STYLE_NAMES.index(layout['style']), CARRIERS.index(layout['texts'][0]['carrier']),
                       [scores['dimensions'][key] for key in SCORE_KEYS], scores['objective'],elements,element_mask,element_types))
        metadata.append({'split': split, 'event': event, 'group': f'{split}/{event}/{number:03d}',
                         'path': str(image_file.relative_to(folder)), 'negative': layout['negative'], **scores})

    (output/'layers.json').write_text(json.dumps(layer_records,ensure_ascii=False,indent=2))
    record = [{'path': str(p.relative_to(ROOT)), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
               'aspect': photo.aspect, 'member': photo.member} for p, photo in zip(paths, photos)]
    (output / 'sources.json').write_text(json.dumps(record, ensure_ascii=False, indent=2))
    indices = list(range(start, len(metadata)))
    ranked = sorted(indices, key=lambda i: metadata[i]['objective'], reverse=True)
    good = [i for i in ranked if metadata[i]['negative'] is None and not metadata[i]['rejected']]
    for loser in ranked:
        eligible = [winner for winner in good if metadata[winner]['objective']-metadata[loser]['objective'] >= 2]
        random.Random(seed+loser).shuffle(eligible)
        for winner in eligible[:4]:
            pairs.append([winner, loser])


def restore_group(output, folder, split, event, paths, arrays, metadata, pairs):
    """Resume only fully published, source-verified groups after an interruption."""
    if not (output/'sources.json').is_file() or not (output/'layers.json').is_file():return False
    sources=json.loads((output/'sources.json').read_text())
    if [s['path'] for s in sources] != [str(p.relative_to(ROOT)) for p in paths]:return False
    if any(s['sha256']!=hashlib.sha256(p.read_bytes()).hexdigest() for s,p in zip(sources,paths)):return False
    records=json.loads((output/'layers.json').read_text())
    if len(records)<15 or any(not (output/r['raster']).is_file() for r in records):return False
    start=len(metadata)
    for r in records:
        for f in r['photos']:
            if f.get('cutoutAsset'):f['cutoutUrl']='data:image/png;base64,'+base64.b64encode((output/f['cutoutAsset']).read_bytes()).decode()
        scores=r['scores'];target,mask=layout_targets(r);elements,em,et=element_targets(r)
        with Image.open(output/r['raster']) as raster:pixels=visual_input(raster.convert('RGB'))
        arrays.append((pixels,target,mask,STYLE_NAMES.index(r['style']),CARRIERS.index(r['texts'][0]['carrier']),
                       [scores['dimensions'][k] for k in SCORE_KEYS],scores['objective'],elements,em,et))
        metadata.append({'split':split,'event':event,'group':str(output.relative_to(folder)),
                         'path':str((output/r['raster']).relative_to(folder)),'negative':r['negative'],**scores})
    ids=list(range(start,len(metadata)));good=[i for i in ids if metadata[i]['negative'] is None and not metadata[i]['rejected']]
    for loser in ids:
        eligible=[i for i in good if metadata[i]['objective']-metadata[loser]['objective']>=2]
        pairs.extend([i,loser] for i in eligible[:4])
    return True


def exemplar_pairs(paths):
    rows = []
    for index, path in enumerate(paths):
        with Image.open(path) as image:
            clean = ImageOps.exif_transpose(image).convert('RGB')
            if index % 3 == 0:
                altered = ImageEnhance.Contrast(clean).enhance(.24)
            elif index % 3 == 1:
                altered = ImageEnhance.Color(clean).enhance(3.4)
            else:
                small = clean.resize((12, 16), Image.Resampling.BOX)
                altered = small.resize(clean.size, Image.Resampling.BILINEAR)
            rows.append(np.stack([visual_input(clean), visual_input(altered)]))
    return np.stack(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--train-groups', type=int, default=160)
    parser.add_argument('--groups-per-test-event', type=int, default=3)
    parser.add_argument('--output', type=Path, default=OUT)
    parser.add_argument('--exemplars',type=Path,default=EXEMPLARS)
    args = parser.parse_args()
    reference_manifest=args.exemplars/'clean_manifest.json'
    refs=json.loads(reference_manifest.read_text()) if reference_manifest.is_file() else {}
    train_refs=[r for r in refs.get('images',[]) if r['split']=='train' and r.get('trainingApproved')]
    if len(train_refs)<200:parser.error('Need >=200 visually reviewed, author-isolated training references')
    torch.set_num_threads(3)
    rng = random.Random(7046)
    heldout = [fingerprint(p) for event in HELD_OUT for p in nonduplicates(files(EVENTS/'val'/event))]
    val_dirs = [d for d in sorted((EVENTS/'val').iterdir()) if d.is_dir() and d.name not in HELD_OUT]
    val_group_paths, validation_fingerprints = [], []
    for directory in val_dirs:
        paths = nonduplicates(files(directory), heldout+validation_fingerprints)
        if len(paths) >= 3:
            val_group_paths.append((directory.name, paths))
            validation_fingerprints.extend(map(fingerprint, paths))
    train_dirs = [d for d in sorted((EVENTS/'train').iterdir()) if d.is_dir()]
    train_group_paths = [(d.name, nonduplicates(files(d), heldout+validation_fingerprints)) for d in train_dirs]
    train_group_paths = [(name, paths) for name, paths in train_group_paths if len(paths) >= 3]
    rng.shuffle(train_group_paths)
    rng.shuffle(val_group_paths)
    boundary = max(4, len(val_group_paths)//2)
    exemplar = nonduplicates([Path(r['path']) for r in train_refs], heldout+validation_fingerprints)
    if len(exemplar)<200:
        parser.error('去重和留出集防泄露过滤后，HQ 参考图不足 200 张。')
    groups = {'train': train_group_paths,
              'validation': val_group_paths[:boundary], 'test': val_group_paths[boundary:]}
    model = load_story_model(STORY_CKPT)
    arrays, metadata, pairs = [], [], []
    used_groups = Counter()
    for split, events in groups.items():
        count = (args.train_groups if split == 'train' else len(events)*args.groups_per_test_event)
        for number in range(count):
            event, paths = events[(number if split == 'train' else number//args.groups_per_test_event)%len(events)]
            mode = ('mixed', 'portrait', 'landscape', 'dark')[number%4]
            n = rng.randint(3, min(9, len(paths)))
            group = sample_group(paths, n, mode, rng) or sample_group(paths, n, 'mixed', rng)
            write_group(args.output, split, event, number, group, model, rng.randrange(10**8),
                        arrays, metadata, pairs)
            used_groups[split] += 1
            if number%10 == 0:
                print(f'{split} {number+1}/{count} · {event} · {len(metadata)} renders', flush=True)
    columns = zip(*arrays)
    keys = ('pixels', 'geometry', 'mask', 'style', 'carrier', 'dimensions', 'objective','elements','elementMask','elementTypes')
    np.savez_compressed(args.output/'tensors.npz', **dict(zip(keys, map(np.asarray, columns))),
                        pairs=np.asarray(pairs), exemplars=exemplar_pairs(exemplar),
                        exemplarIds=np.asarray([next(r['id'] for r in train_refs if Path(r['path'])==p) for p in exemplar]),
                        exemplarWeights=np.asarray([max(1.,np.log1p(next((r['likes'] for r in train_refs if Path(r['path'])==p and r['likes'] is not None),0))) for p in exemplar],dtype=np.float32))
    (args.output/'manifest.json').write_text(json.dumps({
        'candidateCount': len(metadata), 'pairCount': len(pairs), 'groupCounts': dict(used_groups),
        'referenceManifest':str(reference_manifest),'referenceCount':len(exemplar),'referenceSplitsUsed':['train'], 'referenceAuthorProtocol':refs['splitProtocol'],
        'exemplarPreferenceProtocol':'Author-isolated training references only; source-reported likes weight original-versus-degraded preference pairs, not independently annotated human preferences.',
        'heldOutEvents': HELD_OUT, 'members': 'Simulated attribution; source metadata has no uploader identity.',
        'candidates': metadata,
    }, ensure_ascii=False, indent=2))
    print(f'{len(metadata)} real PNGs and {len(pairs)} same-source preference pairs', flush=True)
    from backend.eval_unseen_plogs import run_eval
    run_eval(ROOT/'checkpoints/plog_style_layout_net.pt', dataset=args.output)


if __name__ == '__main__':
    main()
