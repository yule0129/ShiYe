"""Extract actual reference rectangles and select train-only medoid prototypes."""
import sys,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import cv2,numpy as np
from PIL import Image,ImageDraw

def extract(path,ocr):
 im=Image.open(path).convert('RGB');im.thumbnail((480,640));a=np.asarray(im);h,w=a.shape[:2];gray=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY);s=cv2.cvtColor(a,cv2.COLOR_RGB2HSV)[:,:,1]/255
 mean=cv2.blur(gray.astype('float32'),(13,13));var=np.maximum(0,cv2.blur(gray.astype('float32')**2,(13,13))-mean**2)**.5
 mid=cv2.blur(((gray>35)&(gray<220)).astype('float32'),(13,13));natural=((cv2.blur(s.astype('float32'),(13,13))>.17)&(var>14))|((var>24)&(mid>.4))
 mask=cv2.morphologyEx(natural.astype('uint8')*255,cv2.MORPH_CLOSE,np.ones((11,11),'uint8'));mask=cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones((5,5),'uint8'))
 edges=cv2.Canny(gray,40,120);edges=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((5,5),'uint8'))
 candidates=[]
 for binary in (mask,edges):
  contours,_=cv2.findContours(binary,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
  for c in contours:
   x,y,bw,bh=cv2.boundingRect(c);area=bw*bh/(w*h)
   if not .012<area<.65 or bw/w<.08 or bh/h<.07 or not .25<bw/bh<3:continue
   texture=float(natural[y:y+bh,x:x+bw].mean())
   if texture<.36:continue
   b=[x/w,y/h,bw/w,bh/h]
   overlap=lambda c:max(0,min(b[0]+b[2],c[0]+c[2])-max(b[0],c[0]))*max(0,min(b[1]+b[3],c[1]+c[3])-max(b[1],c[1]))
   if sum(overlap(c) for c in ocr)>.22*area:continue
   candidates.append(([x/w,y/h,bw/w,bh/h],area*texture))
 adjusted=[]
 for b,score in candidates:
  nested=[c for c,_ in candidates if .08<b[2]*b[3] and .08<c[2]*c[3]/(b[2]*b[3])<.45 and c[0]>=b[0] and c[1]>=b[1] and c[0]+c[2]<=b[0]+b[2] and c[1]+c[3]<=b[1]+b[3]]
  adjusted.append((b,score*(.15 if len(nested)>=3 else 1)))
 candidates=adjusted
 kept=[]
 for b,_ in sorted(candidates,key=lambda x:-x[1]):
  def iou(c):
   x=max(b[0],c[0]);y=max(b[1],c[1]);ov=max(0,min(b[0]+b[2],c[0]+c[2])-x)*max(0,min(b[1]+b[3],c[1]+c[3])-y);return ov/max(1e-8,min(b[2]*b[3],c[2]*c[3]))
  if any(iou(c)>.35 for c in kept):continue
  kept.append(b)
  if len(kept)==8:break
 return sorted(kept,key=lambda b:-b[2]*b[3])

def main():
 reviewed=ROOT/'dataset/plog_exemplars_hq/reviewed_layout_annotations.json'
 if reviewed.exists():
  corpus=json.load(open(ROOT/'dataset/plog_exemplars_hq/clean_manifest.json'));train={r['id']:r for r in corpus['images'] if r['split']=='train' and r.get('trainingApproved')};rows=json.load(open(reviewed))
  for r in rows:
   assert r['sourceId'] in train and r['split']=='train' and r['reviewed']
   assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sourceSha256']
  bank={'method':'Visually checked real train-reference photo regions; approximate source boxes. RALF-inspired retrieval and constrained repair, not the RALF transformer.','referenceCorpusCount':len(corpus['images']),'bankSplit':'train','excludedReferenceSplits':['val','test'],'frequencyStatus':'Representative curated prototypes; population frequency not measured.','prototypes':rows}
  support_path=ROOT/'results/plog_v3/prototype_support.json'
  if support_path.exists():
   support=json.loads(support_path.read_text());geometry_sha=hashlib.sha256(json.dumps([{k:r[k] for k in ('id','sourceSha256','boxes')} for r in rows],sort_keys=True).encode()).hexdigest()
   if support.get('prototypeGeometrySha256')==geometry_sha:
    for r in rows:r['weakTrainingSupport']=support['counts'].get(r['id'],0)
    bank['frequencyStatus']=support['method'];bank['weakSupportReferenceCount']=support['eligibleTrainingReferences']
  (ROOT/'dataset/plog_exemplars_hq/layout_prototypes.json').write_text(json.dumps(bank,ensure_ascii=False,indent=2))
  print('Validated',len(rows),'reviewed source prototypes; no validation/test references used.');return
 m=json.load(open(ROOT/'dataset/plog_exemplars_hq/clean_manifest.json'));rows=[];ocr=json.load(open(ROOT/'results/plog_v3/reference_ocr_boxes.json'))
 for r in m['images']:
  if r['split']!='train' or not r.get('trainingApproved'):continue
  if any(word in r.get('ocrText','') for word in ('低碳环保','招生','招聘','报名热线','10:00-18:00')):continue
  try:b=extract(r['path'],ocr.get(r['path'],[]))
  except (OSError,ValueError):continue
  if len(b)<3:continue
  rows.append({'sourceId':r['id'],'path':r['path'],'sourceSha256':hashlib.sha256(Path(r['path']).read_bytes()).hexdigest(),'split':'train','boxes':b,'count':len(b)})
 result=[];counts={}
 for lo,hi in ((3,4),(5,6),(7,8)):
  group=[r for r in rows if lo<=r['count']<=hi];counts[f'{lo}-{hi}']=len(group)
  if len(group)<5:raise RuntimeError(f'Insufficient extracted references in {lo}-{hi}: {len(group)}; no synthetic prototypes substituted')
  k=min(7,len(group));features=[]
  for r in group:
   f=np.zeros((8,4));f[:len(r['boxes'])]=r['boxes'];features.append(f.flatten())
  a=np.asarray(features);dist=((a[:,None]-a[None])**2).sum(-1);med=[int(np.argmin(dist.sum(0)))]
  while len(med)<k:med.append(int(np.argmax(dist[:,med].min(1))))
  for _ in range(8):
   labels=dist[:,med].argmin(1);new=[]
   for j in range(k):
    ids=np.flatnonzero(labels==j);new.append(int(ids[np.argmin(dist[np.ix_(ids,ids)].sum(0))]) if len(ids) else med[j])
   if new==med:break
   med=new
  for j,index in enumerate(med):result.append({**group[index],'id':f'ref-{lo}-{hi}-{j:02}','bucket':[lo,hi],'clusterSize':int((labels==j).sum())})
 out=ROOT/'dataset/plog_exemplars_hq/layout_prototypes.json';out.write_text(json.dumps({'method':'Apple Vision OCR-filtered OpenCV texture/contour weak detection; true train-reference medoids; not manually annotated boxes or a full RALF reproduction','referenceCorpusCount':len(m['images']),'bankSplit':'train','excludedReferenceSplits':['val','test'],'eligibleCounts':counts,'prototypes':result},ensure_ascii=False,indent=2))
 sheet=Image.new('RGB',(1400,((len(result)+6)//7)*300),'#eeeae1');d=ImageDraw.Draw(sheet)
 for i,r in enumerate(result):
  im=Image.open(r['path']).convert('RGB');im.thumbnail((190,260));x=i%7*200;y=i//7*300;sheet.paste(im,(x,y));
  for b in r['boxes']:d.rectangle((x+b[0]*im.width,y+b[1]*im.height,x+(b[0]+b[2])*im.width,y+(b[1]+b[3])*im.height),outline='#e54a35',width=2)
  d.text((x,y+267),r['id'],fill='black')
 sheet.save(ROOT/'results/plog_v3/prototype_preview.jpg');print(counts,len(result))
if __name__=='__main__':main()
