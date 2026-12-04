"""Actual-photo copy gate regression; no synthetic face detections."""
import json,os
from pathlib import Path
from backend.models.plog_v4_brain import ROOT,ContentAwareV4Router
from backend.models.plog_v4_copy import generate_copy,PORTRAIT_TERMS
router=ContentAwareV4Router()
ui=json.loads((ROOT/'results/plog_v4/ui_v4_acceptance.json').read_text())
paths=[str(ROOT/'public'/p['url'].lstrip('/')) for p in ui['realRequests'][0]['photos']]
features,photos=router.analyze(paths)
assert sum(len(p['faces']) for p in photos)==0,'Fixture must be genuinely zero-face'
cases=[]
for title in ['周末校园手作市集','探店美食咖啡','海边晴空','秋日公园','多人正面合照','校园毕业合照','音乐演出','日常城市漫步']:
 result=generate_copy({'title':title},photos,features)
 text=''.join([result['long'],result['short'],*result['notes']])
 assert not any(t in text for t in PORTRAIT_TERMS)
 cases.append({'title':title,'scene':result['scene'],'totalFaces':result['evidence']['totalFaces'],'portraitCopyTriggered':False})
blocked=generate_copy({'title':'手作市集','userIntent':'拍合照，看镜头笑，这张都在笑。'},photos,features)
assert blocked['userIntentRejected']
old=os.environ.pop('SHIYE_VLM_API_KEY',None)
try:
 result=generate_copy({'title':'手作市集'},photos,features,vlm_hook=lambda **_:(_ for _ in ()).throw(RuntimeError('must not be called without key')))
 assert result['vlmStatus']=='local_no_hook_or_key'
finally:
 if old is not None:os.environ['SHIYE_VLM_API_KEY']=old
portrait=json.loads((ROOT/'results/plog_v4/web_gallery/gallery_report.json').read_text())['portraitEvidence'][:4]
pf,pp=router.analyze([p['path'] for p in portrait]);positive=generate_copy({'title':'多人正面合照'},pp,pf)
assert positive['portraitLanguageAllowed'] and positive['evidence']['totalFaces']>=2
report={'zeroFaceCases':cases,'zeroFacePortraitTriggerRate':0,'contradictoryPromptRejected':True,'noKeyVlmFallbackPassed':True,'positiveGroup':positive,'portraitFiles':[p['path'] for p in portrait]}
(ROOT/'results/plog_v4/final_copy_gate_selfcheck.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps({'zeroFaceGroups':len(cases),'portraitTriggers':0,'triggerRate':'0.0%','positiveTotalFaces':positive['evidence']['totalFaces'],'positivePortraitCopyAllowed':True,'noKeyLocalFallback':True},ensure_ascii=False))
