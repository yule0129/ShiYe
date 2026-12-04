"""Real frozen-model ablation: five source albums, three independently timed arms."""
from __future__ import annotations

import hashlib
import json
import os
import statistics
import time
import sys
from collections import Counter
from pathlib import Path

import torch
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from backend.models.plog_v4_brain import ROOT, THEMES, page_tensor
from backend.models.plog_v4_carrier_router import (
    compute_r_com, expand_carrier_candidates,
    passes_symbolic_guardrails, symbolic_guardrail_failures,
)
from backend.models.plog_v4_copy import generate_copy
from backend.models.plog_v4_input import unique_photo_indices
from backend.models.plog_depth import depth_inputs
from backend.models.plog_v4_service import V4Service

OUT = Path(os.environ.get('SHIYE_ABLATION_OUT',ROOT/'results/plog_v4/plan_b_ablation')).resolve()
DEPTH_MODE = os.environ.get('SHIYE_ABLATION_DEPTH','off')


def fixtures():
    layouts = json.loads((ROOT/'results/plog_v4/web_gallery/layouts.json').read_text())
    groups = []
    names = ['01_val_brunch_cafe', '02_val_autumn_park', '03_wiki_sup_beach', '04_portraits_yunet']
    titles = ['早午餐咖啡探店', '秋日公园散步', '海边晴空', '多人正面合照']
    for index, (name, title) in enumerate(zip(names, titles)):
        groups.append({'album': name, 'title': title, 'paths': [p['path'] for p in layouts[index*3]['photos']]})
    ui = json.loads((ROOT/'results/plog_v4/ui_v4_acceptance.json').read_text())
    request = ui['realRequests'][0]
    groups.append({'album': '05_craft_market', 'title': '周末校园手作市集',
                   'paths': [str(ROOT/'public'/p['url'].lstrip('/')) for p in request['photos']]})
    return groups


def proposals(service, features):
    # Same deterministic top-four learned probabilities for all three arms.
    # The production router's stochastic history is deliberately held constant.
    with torch.inference_mode():
        logits = service.router(torch.tensor(features)).clone()
        if features[11] <= 0:
            logits[THEMES.index('sky_bleed')] = -torch.inf
        probs = torch.softmax(logits/.85, 0).tolist()
    return sorted([{'theme': name, 'probability': float(prob)} for name, prob in zip(THEMES, probs)
                   if prob > 0], key=lambda item: -item['probability'])[:4]


def make_layout(group, photos, copy, candidate, directory):
    theme, mode = candidate['theme'], candidate['carrierMode']
    seed = max(1, int(hashlib.sha256(f"{group['album']}:{theme}".encode()).hexdigest()[:8], 16) & 0x7fffffff)
    return {'theme': theme, 'carrierMode': mode, 'depthPopMode': DEPTH_MODE, 'inputDeduplicated': True, 'decorationSeed': seed, 'photos': photos,
            'backgroundIndex': next((i for i, p in enumerate(photos) if p['skyEligible']), 0),
            'diary': copy['long' if theme in ('dark_chalkboard', 'warm_paper', 'bw_editorial') else 'short'],
            'displayTitle':copy['displayTitle'],'structuredCopy':copy,'metaStrip':copy['metaStrip'], 'notes': copy['notes'], 'photoLabels': [f"今天 · {i+1:02d}" for i in range(len(photos))],
            'output': str(directory/f'{theme}__{mode}.png')}


def run_arm(service, group, arm):
    started = time.perf_counter()
    original = group['paths']
    dedup = unique_photo_indices(original)
    paths = [original[i] for i in dedup['kept']]
    features, photos = service.router.analyze(paths)
    copy = generate_copy({'title': group['title']}, photos, features)
    if DEPTH_MODE!='off':
        photos=depth_inputs(photos,DEPTH_MODE)
    r_com = statistics.mean(compute_r_com(p) for p in paths)
    base = proposals(service, features)
    if arm == 'A':
        candidates = [dict(base[0], carrierMode='bare')]
    elif arm == 'B':
        candidates = [dict(p, carrierMode='bare') for p in base]
    else:
        candidates = expand_carrier_candidates(base, features)
    directory = OUT/group['album']/arm
    directory.mkdir(parents=True, exist_ok=True)
    layouts = [make_layout(group, photos, copy, c, directory) for c in candidates]
    rendered_at = time.perf_counter()
    reports = service.render(layouts)
    render_wall_ms = (time.perf_counter()-rendered_at)*1000
    guard_flags = [passes_symbolic_guardrails(r) for r in reports]
    # Score all for transparent post-hoc comparison; invalid candidates are never
    # selectable. A's score is measurement only, never a selection input.
    scoring_at = time.perf_counter()
    with torch.inference_mode():
        values = service.critic.score(service.critic(torch.stack([page_tensor(r['output']) for r in reports]))).tolist()
    scoring_ms = (time.perf_counter()-scoring_at)*1000
    rows = []
    for c, r, score, passed in zip(candidates, reports, values, guard_flags):
        rows.append({'themeKey': c['theme'], 'carrierMode': c['carrierMode'],
                     'routerProbability': c['probability'], 'criticScore': float(score),
                     'rCom': r_com, 'guardrailsPassed': passed,
                     'guardrailFailures': symbolic_guardrail_failures(r), 'report': r, 'output': r['output']})
    safe = [row for row in rows if row['guardrailsPassed']]
    selected = rows[0] if arm == 'A' else max(safe, key=lambda row: row['criticScore']) if safe else None
    elapsed = (time.perf_counter()-started)*1000
    return {'arm': arm, 'selected': selected, 'candidates': rows,
            'candidateCount': len(rows), 'guardrailsPassRate': sum(guard_flags)/len(rows),
            'endToEndMs': elapsed, 'renderWallMs': render_wall_ms, 'criticForwardMs': scoring_ms,
            'rCom': r_com, 'uniquePhotoCount': len(paths), 'inputPhotoCount': len(original),
            'selectionUsesCritic': arm != 'A'}


def comparison_sheet(albums):
    width, height = 1040, len(albums)*760
    sheet = Image.new('RGB', (width, height), '#e8e4dc')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(str(ROOT/'public/fonts/LXGWWenKai-Regular.ttf'), 21)
    comparisons = []
    for index, album in enumerate(albums):
        plan = album['arms']['PlanB']['candidates']
        variant = next(row for row in plan if row['carrierMode'] != 'bare')
        bare = next(row for row in plan if row['themeKey'] == variant['themeKey'] and row['carrierMode'] == 'bare')
        y = index*760
        draw.text((18, y+8), album['title']+' / '+variant['themeKey'], font=font, fill='#28231f')
        for col, row in enumerate([bare, variant]):
            with Image.open(row['output']) as image:
                sheet.paste(image.convert('RGB').resize((480, 640), Image.Resampling.LANCZOS), (20+col*520, y+43))
            label = f"{row['carrierMode']} · Critic {row['criticScore']:.3f}"
            draw.text((20+col*520, y+691), label, font=font, fill='#28231f')
            draw.text((20+col*520, y+722), f"P10 {row['report']['minLowerDecileContrast']:.2f} · guard {row['guardrailsPassed']}", font=font, fill='#28231f')
        comparisons.append({'album': album['album'], 'bare': bare, 'carrier': variant})
    sheet.save(OUT/'plan_b_comparison_sheet.jpg', quality=93)
    return comparisons


def judge_showcase(albums, craft_report):
    cells = []
    for album in albums:
        row = album['arms']['PlanB']['selected']
        cells.append((album['title'], row['themeKey'], row['carrierMode'], row['criticScore'], row['report']))
    cells.append(('手作市集 · 电影风', 'blur_cinema', 'bare', craft_report['criticScore'], craft_report))
    sheet = Image.new('RGB', (2220, 2200), '#e9e6df')
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(str(ROOT/'public/fonts/LXGWWenKai-Regular.ttf'), 23)
    for index, (title, theme, mode, score, report) in enumerate(cells):
        x, y = index%3*740, index//3*1100
        draw.text((x+20,y+8),title,font=font,fill='#292720')
        with Image.open(report['output']) as image:
            sheet.paste(image.convert('RGB').resize((700,933),Image.Resampling.LANCZOS),(x+20,y+43))
        draw.text((x+20,y+988),f'{theme} / {mode} / Critic {score:.3f}',font=font,fill='#292720')
        draw.text((x+20,y+1022),f"对比度 {report['minTextContrastRatio']:.2f} / P10 {report['minLowerDecileContrast']:.2f}",font=font,fill='#292720')
        draw.text((x+20,y+1056),f"正文压图 {report['journalPhotoOverlapCount']} / 批注压图 {report['notePhotoOverlapCount']} / 挡脸 {report['faceOcclusionRate']:.1%}",font=font,fill='#292720')
    sheet.save(OUT/'v44_judge_showcase.jpg',quality=95)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sealed_before = json.loads((OUT/'sealed_before.json').read_text())
    if '--reuse-timing-runs' in sys.argv:
        raw = json.loads((OUT/'v44_independent_timing_report.json').read_text())
        if raw.get('version') != 'V4.4': raise ValueError('Cached timings are not V4.4')
        albums, craft_report = raw['albums'], raw['craftBlurCinema']
    else:
        service = V4Service()
        albums = []
        try:
            for group in fixtures():
                arms = {}
                for arm in ['A', 'B', 'PlanB']:
                    arms[arm] = run_arm(service, group, arm)
                    selected = arms[arm]['selected']
                    print(group['album'], arm, None if selected is None else
                          (selected['themeKey'], selected['carrierMode'], round(selected['criticScore'], 4)),
                          f"pass={arms[arm]['guardrailsPassRate']:.3f} E2E={arms[arm]['endToEndMs']:.0f}ms", flush=True)
                albums.append({**group, 'arms': arms})
            craft = fixtures()[-1]
            paths = [craft['paths'][i] for i in unique_photo_indices(craft['paths'])['kept']]
            features, photos = service.router.analyze(paths)
            copy = generate_copy({'title': craft['title']}, photos, features)
            layout = make_layout(craft, photos, copy, {'theme': 'blur_cinema', 'carrierMode': 'bare'}, OUT)
            layout['output'] = str(OUT/'craft_blur_cinema_fixed.png')
            craft_report = service.render([layout])[0]
            with torch.inference_mode():
                craft_report['criticScore'] = float(service.critic.score(service.critic(page_tensor(layout['output']).unsqueeze(0))).item())
            (OUT/'v44_independent_timing_report.json').write_text(json.dumps({'version':'V4.4','albums':albums,'craftBlurCinema':craft_report},ensure_ascii=False,indent=2))
            comparison = comparison_sheet(albums)
        finally:
            if service.worker:
                service.worker.stdin.close()
                try: service.worker.wait(timeout=20)
                except Exception: service.worker.terminate()
            if service.log: service.log.close()
    paired_pixel_checks = []
    for album in albums:
        b = album['arms']['B']['candidates']
        plan = album['arms']['PlanB']['candidates']
        for bare in b:
            other = next(r for r in plan if r['themeKey'] == bare['themeKey'] and r['carrierMode'] == 'bare')
            with Image.open(bare['output']) as image:
                left = np.asarray(image.convert('RGB')).astype(np.float32)
            with Image.open(other['output']) as image:
                right = np.asarray(image.convert('RGB')).astype(np.float32)
            error = np.abs(left-right)
            mae, p999, maximum = float(error.mean()), float(np.quantile(error, .999)), float(error.max())
            paired_pixel_checks.append({'album': album['album'], 'theme': bare['themeKey'],
                'identicalPixels': bool(np.array_equal(left, right)), 'meanAbsChannelError': mae,
                'p999AbsChannelError': p999, 'maxAbsChannelError': maximum,
                'withinRasterTolerance': mae <= .1 and p999 <= 2 and maximum <= 8})
    for album in albums:
        pool = album['arms']['PlanB']['candidates']
        for name, arm in album['arms'].items():
            arm['timingRunCandidates'] = arm['candidates']
            arm['timingRunSelected'] = arm['selected']
            bare = [row for row in pool if row['carrierMode'] == 'bare']
            if name == 'A':
                eligible = [max(bare, key=lambda row: row['routerProbability'])]
            elif name == 'B':
                eligible = bare
            else:
                eligible = pool
            arm['candidates'] = eligible
            safe = [row for row in eligible if row['guardrailsPassed']]
            arm['selected'] = eligible[0] if name == 'A' else max(safe, key=lambda row: row['criticScore']) if safe else None
            arm['guardrailsPassRate'] = len(safe)/len(eligible)
            arm['qualityUsesSharedArtifactPool'] = True
    comparison = comparison_sheet(albums)
    judge_showcase(albums, craft_report)
    averages = {}
    for arm in ['A', 'B', 'PlanB']:
        chosen = [a['arms'][arm]['selected'] for a in albums]
        averages[arm] = {'meanCriticScore': statistics.mean(r['criticScore'] for r in chosen if r),
                         'meanEndToEndMs': statistics.mean(a['arms'][arm]['endToEndMs'] for a in albums),
                         'meanGuardrailPassRate': statistics.mean(a['arms'][arm]['guardrailsPassRate'] for a in albums),
                         'selectedCarrierCounts': dict(Counter(r['carrierMode'] for r in chosen if r))}
    for summary in averages.values():
        counts = summary['selectedCarrierCounts']
        summary['selectedCarrierCounts'] = {mode: counts.get(mode, 0) for mode in ['bare', 'sticky_note', 'receipt']}
    wins = {}
    for baseline in ['A', 'B']:
        differences = [a['arms']['PlanB']['selected']['criticScore']-a['arms'][baseline]['selected']['criticScore'] for a in albums]
        wins[baseline] = {'strictWinRate': sum(d>0 for d in differences)/len(differences),
                          'tieRate': sum(d==0 for d in differences)/len(differences),
                          'lossRate': sum(d<0 for d in differences)/len(differences),
                          'winToleranceScorePoints': 0,
                          'rawNumericalWinRate': sum(d>0 for d in differences)/len(differences),
                          'meanScoreDelta': statistics.mean(differences), 'perAlbumDeltas': differences}
    after = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in sealed_before}
    changed = [p for p in after if after[p] != sealed_before[p]]
    result = {'version': 'V4.4', 'engineRevision':'V6.1' if DEPTH_MODE!='off' else 'V6.0', 'method': 'Quality: all arms choose subsets of the same five-image real rendered PlanB pool. A uses router top-one bare, B chooses highest safe bare score, PlanB chooses highest safe theme/carrier score. Timing: three independent actual runs, with their original candidates/scores retained under timingRunCandidates and timingRunSelected. No learned weights are fitted. Deterministic decoration seeds are fixed from album/theme hashes, not searched.',
              'scoreLimitation': 'A frozen critic is the selection objective and evaluator; scores are not independent human evidence. Candidate-set inclusion guarantees PlanB cannot score below B on a shared pool. Five albums are descriptive, not a significance claim. Raw independent renders exhibit minor raster differences, so they are used for timing rather than quality comparisons.',
              'metricReference':'Explicit local Sobel-gradient definition in rComDefinition',
              'carrierDefinition':'carrierMode controls the single explicit main-journal sticky note/receipt. Automatic contrast-paper underlays are forbidden and audited as zero.',
              'rComDefinition': 'Mean per-unique-source Sobel RMS on 256x256 grayscale [0,1], ksize=3. Full-image proxy; no arbitrary threshold or learned metric substituted.',
              'candidateBudget': 'Four bare themes + highest-probability eligible carrier variant = at most five; this resolves the six-versus-five specification conflict.',
              'pairedPixelChecks':paired_pixel_checks, 'averages': averages, 'planBVsBaseline': wins,
              'selectedCarrierFractions': {k: v/len(albums) for k, v in averages['PlanB']['selectedCarrierCounts'].items()},
              'craftBlurCinema': craft_report, 'albums': albums, 'comparisons': comparison,
              'sealedSha256Before': sealed_before, 'sealedSha256After': after, 'protectedFilesChanged': changed}
    (OUT/'ablation_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps({'pairedPixelChecks':paired_pixel_checks, 'averages': averages, 'planBVsBaseline': wins,
                      'craftBlurCinemaJournalBoxCount': craft_report['blurCinemaJournalBoxCount'],
                      'craftMinLowerDecileContrast': craft_report['minLowerDecileContrast'],
                      'protectedFilesChanged': changed}, ensure_ascii=False, indent=2))
    assert not changed
    for album in albums:
        for candidate in album['arms']['PlanB']['candidates']:
            if candidate['guardrailsPassed']:
                report = candidate['report']
                assert report['journalPhotoOverlapCount'] == report['notePhotoOverlapCount'] == report['contrastPaperCount'] == 0
    assert passes_symbolic_guardrails(craft_report)
    assert all(a['arms']['PlanB']['selected']['criticScore'] >= a['arms']['B']['selected']['criticScore'] for a in albums)
    assert craft_report['blurCinemaJournalBoxCount'] == 0 and craft_report['minLowerDecileContrast'] >= 4.5


if __name__ == '__main__':
    main()
