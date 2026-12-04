"""Aggregate actual browser reports; fail closed on any V4.2 acceptance violation."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/plog_v4/modular_v42'
MODULES = ['tokens', 'materials', 'blueprints', 'typography', 'doodles', 'render_v4_html']

def main():
    gallery = json.loads((ROOT / 'results/plog_v4/web_gallery/gallery_report.json').read_text())
    reports = gallery['reports']
    before = json.loads((OUT / 'before_sha256.json').read_text())
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in before}
    changed = [name for name in before if before[name] != after[name]]
    checks = []
    for report in reports:
        criteria = {
            'photoCoverage': .45 <= report['photoCoverage'] <= .68,
            'arrowBudget': 0 <= report['handArrowCount'] <= 1,
            'arrowTextSafe': report['arrowTextCollisionCount'] == 0,
            'arrowPhotoSafe': report['arrowPhotoInteriorStabCount'] == 0,
            'notationBudget': 1 <= report['roughNotationCount'] <= 2,
            'stickerBudget': report['uniqueStickerCount'] <= 2 and report['duplicateStickerCount'] == 0,
            'contrast': report['minTextContrastRatio'] >= 4.5,
            'faces': report['faceOcclusionRate'] == 0 and report['croppedFaceCount'] == 0,
            'grayBorders': report['grayBorderCount'] == 0,
            'content': not report['halfSentence'] and report['kinsokuPassed'],
            'browser': not report['pageErrors'] and report['handwritingFontLoaded'],
            'uniqueSources': len(report['sourcePhotoPaths']) == len(set(report['sourcePhotoPaths'])),
            'backgroundNotRepeated': report['backgroundPhotoPath'] is None or report['sourcePhotoPaths'].index(report['backgroundPhotoPath']) not in report['foregroundSourceIndices'],
        }
        checks.append({'output': report['output'], 'criteria': criteria, 'passed': all(criteria.values())})
    fields = ['photoCoverage', 'textBlockAreaRate', 'handArrowCount', 'roughNotationCount',
              'uniqueStickerCount', 'duplicateStickerCount', 'minTextContrastRatio',
              'faceOcclusionRate', 'croppedFaceCount', 'grayBorderCount',
              'arrowTextCollisionCount', 'arrowPhotoInteriorStabCount', 'renderMs']
    ranges = {key: {'min': min(r[key] for r in reports), 'max': max(r[key] for r in reports)} for key in fields}
    lines = {f'backend/plog_web_renderer/{name}.mjs': len((ROOT / f'backend/plog_web_renderer/{name}.mjs').read_text().splitlines()) for name in MODULES}
    libraries = {}
    for name in ['perfect-arrows', 'rough-notation']:
        package = json.loads((ROOT / 'node_modules' / name / 'package.json').read_text())
        libraries[name] = {'version': package['version'], 'license': package['license']}
    carrier = json.loads((OUT / 'carrier_runtime_checks.json').read_text())
    ui = json.loads((ROOT / 'results/plog_v4/ui_v4_acceptance.json').read_text())
    result = {
        'pageCount': len(reports), 'passedCount': sum(c['passed'] for c in checks),
        'passed': len(reports) == 12 and all(c['passed'] for c in checks) and not changed,
        'metricRanges': ranges, 'moduleLineCounts': lines, 'libraries': libraries,
        'contrastMethod': 'Real Chromium CSS-resolution PNG with text ink hidden, carriers/materials/photos retained. Samples under compact per-line DOM Range rectangles, sRGB linearized to WCAG relative luminance. Reports include mean/std/p10; high-variance low-local-contrast blocks receive paper fallback and are resampled.',
        'arrowPolicy': 'Only edge notes qualify. Real perfect-arrows box-to-box candidates are rejected for length, off-page paths, text/photo/face collisions. Zero accepted arrows is permitted; no decorative arrows are invented to satisfy a minimum.',
        'carrierAndRuntimeTests': carrier, 'ui': {'first': ui['first'], 'second': ui['second'], 'pageErrors': ui['pageErrors'], 'responseCount': len(ui['realResponses'])},
        'protectedFilesChanged': changed, 'protectedSha256Before': before, 'protectedSha256After': after,
        'sealedFiveModelsUnchanged': all(before[name] == after[name] for name in before if name.startswith('checkpoints/')),
        'buildPassed': 'built in' in (OUT / 'build.log').read_text(),
        'perPageChecks': checks, 'reports': reports,
        'modifiedFiles': [*lines, 'package.json', 'package-lock.json', 'backend/render_plog_v4_web_gallery.py',
                          'tools/verify_plog_v42.mjs', 'tools/verify_plog_v42_acceptance.py', 'tools/verify_plog_v4_main.mjs'],
    }
    (OUT / 'acceptance.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    (OUT / 'sealed_after.json').write_text(json.dumps(after, indent=2))
    print(json.dumps({key: result[key] for key in ['pageCount', 'passedCount', 'metricRanges', 'moduleLineCounts', 'sealedFiveModelsUnchanged', 'protectedFilesChanged', 'buildPassed', 'ui']}, ensure_ascii=False, indent=2))
    assert result['passed'] and result['buildPassed'] and not ui['pageErrors']
    assert not carrier['externalRequests']

if __name__ == '__main__':
    main()
