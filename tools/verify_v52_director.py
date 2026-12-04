"""Real sealed-critic generation checks: explicit intent and nonrepeating variants."""
import json,shutil,time
from pathlib import Path
import torch
from PIL import Image
from backend.models.plog_v4_service import V4Service
from backend.models.plog_v4_carrier_router import symbolic_guardrail_failures
from backend.eval_plog_v4_plan_b_ablation import fixtures
ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'results/v5_overnight/v52';OUT.mkdir(parents=True,exist_ok=True)
torch.set_num_threads(2)
service=V4Service();group=fixtures()[-1]
entries=[(Image.open(p).convert('RGB'),{'id':str(i)}) for i,p in enumerate(group['paths'][:4])]
rows=[]
try:
 for i,intent in enumerate(['开心且累，跟老朋友出来玩','雨天一个人安静看电影']):
  result=service.generate(entries,{'title':group['title'],'userIntent':intent,'variationSeed':i})
  for candidate in result['candidates']:assert not symbolic_guardrail_failures(candidate['report']),candidate
  shutil.copy2(ROOT/result['selected']['report']['output'],OUT/f'intent-{i}.png')
  rows.append(result);print(intent,result['copyGate']['long'],result['selected']['variationSignature'],flush=True)
 assert '老朋友' in rows[0]['copyGate']['long'] and '累' in rows[0]['copyGate']['long']
 assert '雨天' in rows[1]['copyGate']['long'] and '电影' in rows[1]['copyGate']['long']
 history=[]
 for i in range(3):
  result=service.generate(entries,{'title':group['title'],'userIntent':'开心且累，跟老朋友出来玩','variationSeed':i+3,'excludeSignatures':history})
  selected=result['selected'];assert selected['variationSignature'] not in history
  assert all(not symbolic_guardrail_failures(c['report']) for c in result['candidates'])
  history.append(selected['variationSignature']);rows.append(result);shutil.copy2(selected['report']['output'],OUT/f'variation-{i}.png');print('variation',history[-1],len(result['candidates']),flush=True)
 portraits=fixtures()[3]
 portrait_entries=[(Image.open(p).convert('RGB'),{'id':f'portrait-{i}'}) for i,p in enumerate(portraits['paths'])]
 portrait=service.generate(portrait_entries,{'title':'多人正面合照','variationSeed':1})
 assert portrait['copyGate']['evidence']['totalFaces']>=2
 assert any(c['mirror'] for c in portrait['candidates'])
 assert all(not symbolic_guardrail_failures(c['report']) for c in portrait['candidates'])
 invalid=[]
 for data in [{'variationSeed':-1},{'variationSeed':True},{'excludeSignatures':'bad'},{'carrierMode':'unknown'}]:
  try:service.generate(entries,data)
  except ValueError:invalid.append(data)
  else:raise AssertionError(f'Invalid parameters accepted: {data}')
 (OUT/'director_backend.json').write_text(json.dumps({'intentRuns':rows[:2],'variationRuns':rows[2:],'uniqueSignatures':history,'portraitMirrorRun':portrait,'invalidParametersRejected':invalid,'allReturnedCandidatesPassed':True},ensure_ascii=False,indent=2))
finally:
 if service.worker:service.worker.stdin.close();service.worker.wait(timeout=30)
