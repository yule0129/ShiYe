"""Measure train-reference support for reviewed prototypes, with weak-label caveats."""
import json,sys,collections,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from backend.build_plog_prototypes import extract
corpus=json.loads((ROOT/'dataset/plog_exemplars_hq/clean_manifest.json').read_text());ocr=json.loads((ROOT/'results/plog_v3/reference_ocr_boxes.json').read_text());path=ROOT/'dataset/plog_exemplars_hq/layout_prototypes.json';bank=json.loads(path.read_text());prototypes=bank['prototypes'];counts=collections.Counter();assignments=[]
def features(boxes):
 b=np.asarray(sorted(boxes,key=lambda b:-b[2]*b[3]));t=np.linspace(0,1,8);u=np.linspace(0,1,len(b));return np.stack([np.interp(t,u,b[:,j]) for j in range(4)]).T
for r in corpus['images']:
 if r['split']!='train' or not r.get('trainingApproved'):continue
 if any(x in r.get('ocrText','') for x in ('低碳环保','招生','招聘','报名热线','10:00-18:00')):continue
 try:boxes=extract(r['path'],ocr.get(r['path'],[]))
 except (OSError,ValueError):continue
 if len(boxes)<3:continue
 bucket=[3,4] if len(boxes)<=4 else [5,6] if len(boxes)<=6 else [7,8];options=[p for p in prototypes if p['bucket']==bucket];f=features(boxes)
 distance,p=min((float(np.mean((f-features(p['boxes']))**2)),p) for p in options);counts[p['id']]+=1;assignments.append({'sourceId':r['id'],'split':'train','detectedRegionCount':len(boxes),'prototype':p['id'],'distance':distance})
geometry_sha=hashlib.sha256(json.dumps([{k:p[k] for k in ('id','sourceSha256','boxes')} for p in prototypes],sort_keys=True).encode()).hexdigest()
result={'prototypeGeometrySha256':geometry_sha,'method':'Nearest reviewed prototype to OCR-filtered OpenCV weak photo-region boxes; support frequency is an estimate, not manually labeled true photo-count frequency.','usedSplits':['train'],'excludedSplits':['val','test'],'eligibleTrainingReferences':len(assignments),'counts':dict(counts),'assignments':assignments};(ROOT/'results/plog_v3/prototype_support.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));
for p in prototypes:p['weakTrainingSupport']=counts[p['id']]
bank['frequencyStatus']=result['method'];bank['weakSupportReferenceCount']=len(assignments);path.write_text(json.dumps(bank,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='assignments'},ensure_ascii=False,indent=2))
