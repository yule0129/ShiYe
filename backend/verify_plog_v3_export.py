"""Check actual downloaded PNGs at the real detector-mask coordinates."""
import json
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'results/plog_ui_acceptance';r=json.loads((out/'playwright_report.json').read_text());a=np.asarray(Image.open(out/'unmasked-exported.png').convert('RGB'));b=np.asarray(Image.open(out/'privacy-exported.png').convert('RGB'));changed=np.max(abs(a.astype(float)-b),2)>20;records=[]
for p in r['privacyExport']['maskCenters']:
 x,y=round(p['x']),round(p['y']);valid=0<=x<720 and 0<=y<960
 records.append({**p,'inCanvas':valid,'pixelBefore':a[y,x].tolist() if valid else None,'pixelAfter':b[y,x].tolist() if valid else None,'coveredAtExport':bool(valid and np.max(abs(b[y,x].astype(float)-[255,249,232]))<5)})
result={'matchingSizes':a.shape==b.shape==(960,720,3),'changedPixelCount':int(changed.sum()),'maskCount':len(records),'allMaskCentersCoveredAtExport':bool(records) and all(p['coveredAtExport'] for p in records),'photoSwapActuallyRequested':r['swapAction']['available'],'heroActionBackendVerified':r['heroAction']['backendRoleVerified'],'maskCenters':records,'scope':'Real downloaded denim-cloud export; checks detector mask centers, not detector recall or completeness of face discovery.'}
(ROOT/'results/plog_v3/export_pixel_verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));assert result['matchingSizes'] and result['changedPixelCount']>0 and result['allMaskCentersCoveredAtExport']
