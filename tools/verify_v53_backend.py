"""Real frozen-model regression and isolated local HTTP fixtures for copy gating."""
import json,os,time,threading,hashlib
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from PIL import Image
import torch
from backend.models.plog_v4_service import V4Service
from backend.models.plog_v4_copy import generate_copy,copy_allowed,cliche_hits,validate_remote
from backend.models.plog_v4_carrier_router import symbolic_guardrail_failures
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/v5_overnight/v53';torch.set_num_threads(2)
PROMPT='今天去鼓浪屿走断腿，但沙茶面巨好吃，跟室友拍了好多糊图'
names=['market_stall','craft_tools','painting_detail','half_finished','finished_charm','friends_group','rain_walk','rain_cafe','campus_library']
entries=[(Image.open(ROOT/f'public/photos/{name}.jpg').convert('RGB'),{'id':name}) for name in names]
service=V4Service();started=time.perf_counter();results={}
try:
 r=service.generate(entries[:4],{'title':'周末校园手作市集','userIntent':PROMPT});assert r['copyGate']['evidence']['totalFaces']==0
 assert 80<=r['copyGate']['textStatistics']['totalCharacters']<=120
 assert 28<=len(r['copyGate']['lead']['long'])<=48 and 18<=len(r['copyGate']['lead']['short'])<=32
 assert 15<=len(r['copyGate']['metaStrip'])<=30
 assert not cliche_hits([r['copyGate'][k] for k in ('displayTitle','long','short','photoCaptions','metaStrip')]);assert not copy_allowed('看镜头微笑',r['copyGate']['evidence'])
 assert all(not symbolic_guardrail_failures(c['report']) for c in r['candidates']);results['unseenInput']=r
 pairs=[];signatures=[]
 for seed in range(1,4):
  r=service.generate(entries[:4],{'userIntent':PROMPT,'variationSeed':seed,'excludeThemeCarrierPairs':pairs,'excludeSignatures':signatures})
  p=r['selected'];pair=p['themeKey']+':'+p['carrierMode'];assert pair not in pairs;pairs.append(pair);signatures.append(p['variationSignature']);results.setdefault('rolls',[]).append(r)
 r=service.generate(entries,{'userIntent':PROMPT,'variationSeed':0});assert r['pagination']==[5,4];assert [p['pageLabel'] for p in r['pages']]==['01 / 02','02 / 02'];assert [p['mirror'] for p in r['pages']]==[False,True]
 assert all(not symbolic_guardrail_failures(p['report']) for p in r['pages']);results['ninePhotos']=r
 # Cloud transport is exercised against a local server; these are validation
 # fixtures, never counted as aesthetic or model-quality observations.
 photos=service.router.analyze([str(ROOT/f'public/photos/{name}.jpg') for name in names[:3]])
 ev=results['unseenInput']['copyGate']['evidence'];local=results['unseenInput']['copyGate'];bad={'displayTitle':'Daily','lead':'大家看镜头微笑，记录今天精彩美好的合照。','photoCaptions':['微笑看镜头','开心的合影'],'metaTags':[]};assert not validate_remote(bad,ev,PROMPT,local)
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_POST(self):
   payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])));assert 'photo_paths' not in json.dumps(payload)
   output={'choices':[{'message':{'content':json.dumps(Handler.proposal,ensure_ascii=False)}}]};raw=json.dumps(output).encode();self.send_response(200);self.end_headers();self.wfile.write(raw)
 Handler.proposal=bad
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
 try:
  with patch.dict(os.environ,{'SHIYE_LLM_API_KEY':'local-fixture','SHIYE_LLM_BASE_URL':f'http://127.0.0.1:{server.server_port}/v1','SHIYE_LLM_MODEL':'local-validation-fixture'}):
   fallback=generate_copy({'userIntent':PROMPT},photos[1],photos[0]);assert fallback['vlmStatus']=='remote_rejected_local_fallback'
   Handler.proposal={k:local[k] for k in ('displayTitle','photoCaptions','metaTags')};Handler.proposal['lead']=local['lead']['long']
   accepted=generate_copy({'userIntent':PROMPT},photos[1],photos[0]);assert accepted['vlmStatus']=='remote_grounded'
 finally:server.shutdown();server.server_close()
 results['copyGuardTests']={'totalFaces':ev['totalFaces'],'frontalHallucinationRejected':True,'clicheBlacklistHits':len(cliche_hits(local['long'])),'remoteInvalidJsonRejected':not validate_remote({},ev,PROMPT,local),'localHttpFallbackVerified':True,'localHttpValidResponseAccepted':True,'transportFixtureOnlyNoCloudModelCalled':True}
 results['elapsedMs']=(time.perf_counter()-started)*1000;(OUT/'backend_acceptance.json').write_text(json.dumps(results,ensure_ascii=False,indent=2));print(json.dumps({'pairs':pairs,'pages':r['pagination'],'elapsedMs':results['elapsedMs'],'guard':results['copyGuardTests']},ensure_ascii=False))
finally:
 if service.worker:service.worker.stdin.close();service.worker.wait(timeout=30)
