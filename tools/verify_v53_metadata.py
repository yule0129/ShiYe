"""Metadata fixtures verify parsing/order only; never model-quality observations."""
import json,subprocess,tempfile
from pathlib import Path
from PIL import Image
from backend.models.plog_v4_copy import generate_copy
from backend.models.plog_v4_service import V4Service
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/v5_overnight/v53'
with tempfile.TemporaryDirectory(prefix='shiye-exif-') as folder:
 paths=[]
 for index,time in enumerate(['2025:10:11 14:20:00','2025:10:11 18:45:00']):
  p=Path(folder)/f'{index}.jpg';image=Image.open(ROOT/'public/photos/market_stall.jpg');exif=Image.Exif();exif[36867]=time;image.save(p,exif=exif);paths.append(str(p))
 script="import fs from 'node:fs';import{readExifCaptureTime,balancedPages}from'./shared/plogLayout.mjs';const files=JSON.parse(process.argv[1]);console.log(JSON.stringify({dates:files.map(f=>{let b=fs.readFileSync(f);return readExifCaptureTime(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength));}),sizes:Object.fromEntries([7,8,9,10,12,18].map(n=>[n,balancedPages(Array.from({length:n},(_,i)=>({index:i}))).map(p=>p.length)])),order:balancedPages([{index:0,capturedAt:'2025-10-11T18:45:00'},{index:1,capturedAt:'2025-10-11T14:20:00'}])[0].map(r=>r.index)}));"
 parsed=json.loads(subprocess.check_output(['node','--input-type=module','-e',script,json.dumps(paths)],cwd=ROOT,text=True));assert parsed['dates']==['2025-10-11T14:20:00','2025-10-11T18:45:00'];assert parsed['order']==[1,0];assert parsed['sizes']['12']==[4,4,4]
 # No model is loaded here; appearance inputs are irrelevant to EXIF extraction.
 from backend.models.plog_v4_copy import capture_metadata
 dates=capture_metadata([{'path':p} for p in paths],{'pageIndex':1,'pageCount':2});assert dates['timeSpan']=='14:20–18:45' and dates['dateSource']=='exif'
 result={'scope':'Synthetic EXIF metadata on existing local image fixtures; no training or quality metric uses these files.','browserParser':parsed,'serverMetadata':dates,'fixturesDeletedAfterTest':True};(OUT/'metadata_tests.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(result)
