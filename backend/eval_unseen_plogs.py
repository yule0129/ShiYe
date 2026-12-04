"""Export five ranked style winners for each of four held-out photo groups."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from PIL import Image, ImageDraw
import torch

from backend.generate_plog_batch import EVENTS, HELD_OUT, OUT, STORY_CKPT, fingerprint, load_photos
from backend.models.parametric_plog_engine import STYLE, font, generate
from backend.models.photo_analyzer import load_story_model, story_roles
from backend.models.plog_aesthetic_scorer import STYLE_NAMES, load_critic

OUTPUT = ROOT/'results/plog_unseen_eval'
CASES = (
    ('01_three_photos', (10, 12, 21), '展厅里的颜色', '从墙上的大画到展柜里的小人，三张就能记下这一趟。'),
    ('02_eight_mixed', (11, 4, 9, 19, 28, 33, 39, 48), '人声里的夜市', '有人拍招牌，有人拍吃的，也有人把一路走过的热闹拍了下来。'),
    ('03_dark_stage', (1, 6, 15, 39, 43), '灯暗下来之后', '琴键、灯光和台下的人，在同一页上各有一处。'),
    ('04_all_portrait', (8, 25, 31, 36, 46), '进书店逛一圈', '从门外走到书架深处，竖着拍下每一处想回看的角落。'),
)


def verify_unseen(paths, folder):
    corpus_manifest = folder/'manifest.json'
    known = set()
    training_refs=set()
    if corpus_manifest.exists():
        corpus=json.loads(corpus_manifest.read_text())
        candidates = corpus['candidates']
        reference_manifest=Path(corpus.get('referenceManifest',''))
        if reference_manifest.is_file():
            training_refs={Path(r['path']) for r in json.loads(reference_manifest.read_text()).get('images',[])
                           if r['split']=='train' and r.get('trainingApproved')}
        if set(HELD_OUT) & {row['event'] for row in candidates}:
            raise RuntimeError('An unseen event appears in the candidate corpus.')
        for group in folder.glob('*/*/*/sources.json'):
            known.update(ROOT/item['path'] for item in json.loads(group.read_text()))

    legacy_manifest = EVENTS.parent/'manifest.json'
    prior_train = json.loads(legacy_manifest.read_text())['train']
    if set(HELD_OUT) & prior_train.keys():
        raise RuntimeError('An unseen event appears in the prior E2ECAEventNet training manifest.')
    legacy_paths = set()
    for rows in prior_train.values():
        for item in rows:
            original = Path(item['path'])
            portable = EVENTS.parent.joinpath(*original.parts[-4:])
            source = original if original.is_file() else portable
            if source.is_file():
                legacy_paths.add(source)

    valid_prior = 0
    fingerprints = []
    for path in known | legacy_paths | training_refs:
        try:
            fingerprints.append(fingerprint(path))
            valid_prior += path in legacy_paths
        except (OSError, ValueError):
            continue
    for path in paths:
        identity, phash, ratio, _ = fingerprint(path)
        if any(identity == h or ((phash^d).bit_count() <= 5 and abs(ratio/r-1) < .15)
               for h, d, r, _ in fingerprints):
            raise RuntimeError(f'Held-out photo matches a rendered-corpus or prior event-training source: {path.name}')
    return {
        'method': 'Event exclusion and fingerprints of RGB pixels plus near-duplicate dHash with aspect guard.',
        'renderedCorpusSources': len(known),
        'trainingReferences':len(training_refs),
        'priorEventTrainingSources': valid_prior,
        'unseenSources': len(paths),
    }


def run_eval(checkpoint, output=OUTPUT, dataset=OUT):
    torch.set_num_threads(3)
    story = load_story_model(STORY_CKPT)
    critic = load_critic(checkpoint)
    path_groups = [[EVENTS/'val'/event/f'{event}_{number:03}.jpg' for number in case[1]]
                   for event, case in zip(HELD_OUT, CASES)]
    verification = verify_unseen([p for group in path_groups for p in group], dataset)
    output.mkdir(parents=True, exist_ok=True)
    results = []
    thumbs = []
    for event, (case, _, title, subtitle), paths in zip(HELD_OUT, CASES, path_groups):
        photos = load_photos(paths, 79)
        if case == '02_eight_mixed' and not {'portrait', 'landscape'} <= {p.aspect for p in photos}:
            raise RuntimeError('Mixed case requires both portrait and landscape originals.')
        if case == '03_dark_stage' and not np.mean([p.brightness for p in photos]) < .30:
            raise RuntimeError('Dark case must have a mean luminance below .30.')
        if case == '04_all_portrait' and any(photo.aspect != 'portrait' for photo in photos):
            raise RuntimeError('Portrait case contains a non-portrait original.')
        roles = story_roles(photos, story)
        ranked, renders = generate(photos, roles, title, subtitle, critic)
        directory = output/case
        directory.mkdir(exist_ok=True)
        winners = []
        for style in STYLE_NAMES:
            winner = next((l for l in ranked if l['style'] == style), None)
            if winner is None:
                raise RuntimeError(f'No publishable layout for {case}: {style}')
            filename = directory/f'{style}.png'
            image = renders[winner['id']]
            image.save(filename, compress_level=4)
            thumbs.append((case, style, image.copy()))
            winners.append({'image': filename.name, **winner})
        entry = {
            'case': case, 'event': event, 'title': title,
            'sources': [{'path': str(p.relative_to(ROOT)), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                         **photo.metadata(), 'simulatedMember': photo.member_name} for p, photo in zip(paths, photos)],
            'winnerCount': len(winners), 'qualifiedCandidateCount': len(ranked), 'winners': winners,
        }
        (directory/'scores.json').write_text(json.dumps(entry, ensure_ascii=False, indent=2))
        results.append({key: entry[key] for key in ('case', 'event', 'title', 'winnerCount', 'qualifiedCandidateCount')})
        print(f'{case} · {len(photos)} photos · {len(winners)} PNGs', flush=True)

    sheet = Image.new('RGB', (1250, 1472), '#eeebe3')
    draw = ImageDraw.Draw(sheet)
    for i, (case, style, image) in enumerate(thumbs):
        column, row = i%5, i//5
        image.thumbnail((231, 326), Image.Resampling.LANCZOS)
        x, y = column*250, row*368
        sheet.paste(image, (x+(250-image.width)//2, y+9))
        draw.text((x+125, y+347), STYLE[style]['name'], font=font(19, True),
                  fill='#262621', anchor='mt')
    sheet.save(output/'contact_sheet.jpg', quality=91)
    (output/'summary.json').write_text(json.dumps({
        'checkpoint': str(checkpoint), 'criticLoaded': critic is not None, 'imageCount': len(thumbs),
        'provenance': verification,
        'memberAttribution': 'Benchmark files lack uploader IDs. Member labels are simulated.',
        'faceMeasurement': 'Projected detector boxes or skin/saliency fallback regions.',
        'cases': results,
    }, ensure_ascii=False, indent=2))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, default=ROOT/'checkpoints/plog_style_layout_net.pt')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    parser.add_argument('--dataset', type=Path, default=OUT)
    args = parser.parse_args()
    run_eval(args.checkpoint, args.output, args.dataset)


if __name__ == '__main__':
    main()
