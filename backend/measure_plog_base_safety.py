"""Measure alpha connected components and Chinese line starts on stored layers."""
from pathlib import Path
import json,hashlib
import numpy as np,cv2
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def measure():
 corpus=ROOT/'results/plog_candidate_training_v21';m=json.loads((corpus/'manifest.json').read_text());look={};cache={};badstarts=set('。，、！？：；」』）》')
 for p in corpus.glob('*/*/*/layers.json'):
  for r in json.loads(p.read_text()):
   bad=False
   for f in r['photos']:
    if not f.get('cutoutAsset'):continue
    asset=p.parent/f['cutoutAsset']
    if asset not in cache:
     a=np.asarray(Image.open(asset).getchannel('A'));n,_,s,_=cv2.connectedComponentsWithStats((a>128).astype('uint8'),8);areas=s[1:,cv2.CC_STAT_AREA];largest=max(areas,default=0);cache[asset]=any(x<max(largest*.05,a.size*.008) for x in areas if x!=largest)
    bad|=cache[asset]
   look[str((p.parent/r['raster']).relative_to(corpus))]={'matteFragments':bool(bad),'kinsokuFailed':any(line and line[0] in badstarts for t in r['texts'] if not t['vertical'] for line in t['lines'])}
 out=[]
 for r in m['candidates']:
  extra=look[r['path']];out.append({**extra,'unsafe':r['maxProtectedRegionOcclusion']>0 or r['minimumContrast']<4.5 or extra['matteFragments'] or extra['kinsokuFailed']})
 p=ROOT/'results/plog_v3/base_safety_labels.json';p.write_text(json.dumps({'manifestSha256':hashlib.sha256((corpus/'manifest.json').read_bytes()).hexdigest(),'images':out,'matteAssetCount':len(cache),'unsafeCount':sum(r['unsafe'] for r in out)},indent=2));print('Measured',len(out),'rasters and',len(cache),'real alpha assets')
if __name__=='__main__':measure()
