"""Audit real v3.1 renders and sealed checkpoint bytes; never writes weights."""
from pathlib import Path
import collections,hashlib,json,re,sys
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results/plog_v31';OUT.mkdir(exist_ok=True)
base=json.loads((OUT/'checkpoints_before.json').read_text())
current={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in base}
sealed={'allCheckpointsUnchanged':current==base,'before':base,'after':current}
(OUT/'sealed_after.json').write_text(json.dumps(sealed,indent=2))
rows=[]
for file in sorted((ROOT/'results/plog_unseen_eval').glob('*/scores.json')):
 for l in json.loads(file.read_text())['winners']:
  s=l['scores'];texts=l['texts'];notes=[t for t in texts if t['kind']=='note'];ends=[re.split('[。！？]',t['text'].rstrip('。！？'))[-1] for t in notes]
  photo=s['journalPrior']['photoCoverageRate'];density=s['textDensity'];white=s['whitespaceRate'];target=l.get('densityPolicy',{}).get('target',[.13,.16])
  row=dict(case=file.parent.name,style=l['style'],pageVersion=l.get('pageVersion'),skeleton=l.get('skeleton'),photoCoverage=photo,textDensity=density,whitespace=white,protectedOcclusion=s['maxProtectedRegionOcclusion'],total=s['total'],critic=s.get('critic'),imageExists=(file.parent/(l['style']+'.png')).is_file(),cutouts=[{'id':f['id'],'quality':f.get('cutoutAdmission')} for f in l['photos'] if f.get('cutoutUrl')])
  row['geometrySha256']=hashlib.sha256(json.dumps([(f['id'],f['box'],f['rotation'],bool(f.get('cutoutUrl'))) for f in l['photos']],sort_keys=True).encode()).hexdigest()
  row['checks']={'currentProtocol':l.get('pageVersion')==9,'photoTarget':.58<=photo<=.66,'textTarget':target[0]<=density<=target[1],'whitespaceTarget':.15<=white<=.22,'zeroOcclusion':s['maxProtectedRegionOcclusion']==0,'kinsoku':all(not re.match('[。，、！？：；」』）》]',line) for t in texts for line in t['lines']),'uniqueCopy':len(ends)==len(set(ends)),'noTechnicalCanvasLabels':not any(word in t['text'] for t in texts for word in ['全景与特写','幕后花絮','PopOut','Reverse180']),'validCutouts':all(f.get('cutoutAdmission',{}).get('valid',False) for f in l['photos'] if f.get('cutoutUrl'))}
  if row['imageExists']:
   with Image.open(file.parent/(l['style']+'.png')) as im:row['renderSize']=list(im.size)
  row['checks']['compactPage']=row.get('renderSize')==[720,960]
  rows.append(row)
counts=collections.Counter(r['skeleton'] for r in rows)
report={'scope':'Real offline render JSON, detector/fallback protection regions, frozen critic forward; no training metrics recomputed.','sealed':sealed,'renderCount':len(rows),'skeletonDiversity':{'uniqueSkeletons':len(counts),'top1SkeletonFrac':max(counts.values(),default=0)/max(1,len(rows)),'counts':dict(counts)},'checksPassed':{k:sum(r['checks'][k] for r in rows) for k in (rows[0]['checks'] if rows else [])},'renders':rows}
report['allTargetsMet']=len(rows)==20 and current==base and all(all(r['checks'].values()) for r in rows) and report['skeletonDiversity']['top1SkeletonFrac']<=.30
report['skeletonDiversity']['uniqueGeometrySignatures']=len({r['geometrySha256'] for r in rows})
(OUT/'model_acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ('renders','sealed')},ensure_ascii=False,indent=2))
if not sealed['allCheckpointsUnchanged']:sys.exit('Checkpoint seal mismatch')
