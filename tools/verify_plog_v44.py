"""Live API cache/validation regression and fail-closed geometry checks."""
from pathlib import Path
import copy
import json
import sys
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.models.plog_v4_carrier_router import passes_symbolic_guardrails

OUT = ROOT/'results/plog_v4/plan_b_ablation'
base = json.loads((ROOT/'results/plog_v4/ui_v4_acceptance.json').read_text())['realRequests'][0]
base.pop('themeKey', None)
base['excludeThemes'] = []
records = []


def call(data):
    response = requests.post('http://127.0.0.1:8000/api/generate_plog_candidates', json=data, timeout=180)
    response.raise_for_status()
    result = response.json()
    for row in result['candidates']:
        assert passes_symbolic_guardrails(row['report'])
        assert row['report']['journalPhotoOverlapCount'] == 0
        assert row['report']['notePhotoOverlapCount'] == 0
        assert row['report']['contrastPaperCount'] == 0
        assert row['guardrailsPassed']
    records.append(result)
    return result


auto = call(base)
assert 4 <= auto['proposedCandidateCount'] <= 5
bare = call({**base, 'themeKey': 'warm_paper', 'carrierMode': 'bare'})
sticky = call({**base, 'themeKey': 'warm_paper', 'carrierMode': 'sticky_note'})
repeat = call({**base, 'themeKey': 'warm_paper', 'carrierMode': 'bare'})
receipt = call({**base, 'themeKey': 'bw_editorial', 'carrierMode': 'receipt'})
assert bare['selected']['imageUrl'] != sticky['selected']['imageUrl']
assert repeat['selected']['imageUrl'] == bare['selected']['imageUrl'] and repeat['selected']['cached']
assert receipt['selected']['carrierMode'] == 'receipt'
invalid = requests.post('http://127.0.0.1:8000/api/generate_plog_candidates', json={**base, 'carrierMode': 'bogus'}, timeout=30)
assert invalid.status_code == 400
perturbations = []
for key in ['journalPhotoOverlapCount', 'notePhotoOverlapCount', 'contrastPaperCount']:
    report = copy.deepcopy(bare['selected']['report'])
    report[key] = 1
    assert not passes_symbolic_guardrails(report)
    del report[key]
    assert not passes_symbolic_guardrails(report)
    perturbations.append(key)
result = {'records': records, 'invalidCarrierStatus': invalid.status_code,
          'cacheSeparatedByCarrier': bare['selected']['imageUrl'] != sticky['selected']['imageUrl'],
          'cacheReused': repeat['selected']['cached'], 'strictGeometryFieldsTested': perturbations}
(OUT/'v44_api_checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
print(json.dumps({'requests': len(records), 'cacheSeparatedByCarrier': result['cacheSeparatedByCarrier'],
                  'cacheReused': result['cacheReused'], 'invalidCarrierStatus': invalid.status_code}))
