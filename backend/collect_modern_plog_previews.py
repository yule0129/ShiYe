"""Collect public Canva Plog previews for visual curation only. Never trains."""
from __future__ import annotations
import concurrent.futures,hashlib,html,io,json,re,subprocess,time
from pathlib import Path
from urllib.request import Request,urlopen
from collections import Counter
import cv2,numpy as np
from PIL import Image,ImageOps,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
HQ=ROOT/'dataset/plog_exemplars_hq'
RAW=HQ/'downloaded_candidates';RAW.mkdir(parents=True,exist_ok=True)
OUT=ROOT/'results/hq_exemplar_review';OUT.mkdir(parents=True,exist_ok=True)

def dhash(im):
 a=np.asarray(im.convert('L').resize((9,8)));v=0
 for b in (a[:,1:]>a[:,:-1]).flat:v=(v<<1)|int(b)
 return v

def feature(im):
 im=im.copy();im.thumbnail((768,1024));rgb=np.asarray(im);gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY);h,w=gray.shape
 cells=np.zeros((8,6),np.uint8)
 for row in range(8):
  for col in range(6):
   patch=gray[row*h//8:(row+1)*h//8,col*w//6:(col+1)*w//6]
   hist=np.bincount(patch.ravel(),minlength=256).astype(float);hist/=hist.sum()
   entropy=-sum(v*np.log2(v) for v in hist if v)
   cells[row,col]=entropy>6 and patch.std()>25 and np.mean(patch>245)<.5
 n,labels,stats,_=cv2.connectedComponentsWithStats(cells)
 regions=sum(int(s[4])>=2 for s in stats[1:])
 return {'photographicCellRate':float(cells.mean()),'photoTextureRegions':regions,'textureCellCount':int(cells.sum())}

def fetch(row):
 ident=row['templateId'];path=RAW/(ident+'.jpg')
 try:
  if path.exists():raw=path.read_bytes()
  else:
   with urlopen(Request(row['imageUrl'],headers={'User-Agent':'Mozilla/5.0'}),timeout=18) as r:raw=r.read()
  im=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
  if min(im.size)<360 or not .55<=im.width/im.height<=1.25:return None,'resolution_or_aspect'
  f=feature(im)
  if f['photographicCellRate']<.12:return None,'insufficient_photo_texture'
  if not path.exists():path.write_bytes(raw)
  return {**row,'path':str(path),'width':im.width,'height':im.height,'sha256':hashlib.sha256(raw).hexdigest(),'dhash':f'{dhash(im):016x}',**f},None
 except Exception as e:return None,type(e).__name__

def sheets(rows):
 font=ImageFont.truetype(str(ROOT/'public/fonts/LXGWWenKai-Regular.ttf'),15)
 for batch in range((len(rows)+59)//60):
  selected=rows[batch*60:(batch+1)*60];sheet=Image.new('RGB',(1320,((len(selected)+5)//6)*314),'#f2f0eb');d=ImageDraw.Draw(sheet)
  for i,row in enumerate(selected):
   x=(i%6)*220;y=(i//6)*314
   with Image.open(row['path']) as src:im=src.convert('RGB')
   im.thumbnail((210,280),Image.Resampling.LANCZOS);sheet.paste(im,(x+(220-im.width)//2,y+4))
   d.text((x+5,y+286),f"{batch*60+i+1:03} {row['templateId']}",fill='#222',font=font)
   d.text((x+5,y+303),f"中文{row.get('chineseCharacters',0)}字 · 照片区{row['textureCellCount']}",fill='#666',font=font)
  sheet.save(OUT/f'page_{batch+1:02}.jpg',quality=92)

def main():
 pages=[]
 for p in sorted(HQ.glob('canva_public_pages_*.json')):pages+=json.loads(p.read_text()).get('results',[])
 urls={}
 for page in pages:
  for u in page.get('image_links',[]):
   m=re.search(r'template.canva.cn/([^/]+)/([^/]+)/([^/]+)/(\d+)w-',u)
   if m:
    ident=m[1]+('-page'+m[3] if m[3]!='0' else '')
    row={'templateId':ident,'sourceTemplateId':m[1],'imageUrl':u,'sourceUrl':f'https://www.canva.cn/templates/{m[1]}/','listingUrl':page['url'],'sourceKind':'public_template_preview','usage':'visual_review_only','trainingApproved':False,'previewWidth':int(m[4])}
    if ident not in urls or row['previewWidth']>urls[ident].get('previewWidth',0):urls[ident]=row
 extra=HQ/'additional_public_sources.json'
 if False and extra.exists(): # Public image CDN returned 403; do not retry blocked downloads.
  for row in json.loads(extra.read_text()).get('images',[]):urls.setdefault(row['templateId'],row)
 print('Unique public preview URLs',len(urls),flush=True)
 all_rows=[];reject=Counter();sha=set();hashes=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  for i,(row,why) in enumerate(pool.map(fetch,urls.values())):
   if row:
    h=int(row['dhash'],16)
    if row['sha256'] in sha or any((h^old).bit_count()<=5 for old in hashes):reject['near_duplicate']+=1
    else:all_rows.append(row);sha.add(row['sha256']);hashes.append(h)
   else:reject[why]+=1
   if i%100==0:print('Downloaded/filter',i,'kept',len(all_rows),dict(reject),flush=True)
 (OUT/'download_manifest.json').write_text(json.dumps({'images':all_rows,'rejectedCounts':dict(reject)},ensure_ascii=False,indent=2))
 executable=Path('/tmp/shiye-plog-ocr')
 if not executable.exists():subprocess.run(['swiftc',str(ROOT/'backend/tools/plog_ocr.swift'),'-O','-o',str(executable)],check=True)
 accepted=[];rejected=[];cache_path=OUT/'ocr_cache.json';cache=json.loads(cache_path.read_text()) if cache_path.exists() else {}
 missing=[r for r in all_rows if r['templateId'] not in cache]
 for start in range(0,len(missing),24):
  batch=missing[start:start+24]
  result=subprocess.run([str(executable),*[r['path'] for r in batch]],capture_output=True,text=True,timeout=240,check=True)
  for line in result.stdout.splitlines():
   data=json.loads(line);cache[Path(data['path']).stem]=data
  cache_path.write_text(json.dumps(cache,ensure_ascii=False))
  print('OCR',min(start+24,len(missing)),'/',len(missing),flush=True)
 for row in all_rows:
  data=cache.get(row['templateId'],{});lines=[line for line in data.get('lines',[]) if line['confidence']>=.4]
  text=''.join(line['text'] for line in lines);cjk=sum('\u4e00'<=c<='\u9fff' for c in text)
  reasons=[]
  if cjk<8:reasons.append('insufficient_chinese_text')
  if len(lines)<3:reasons.append('insufficient_text_regions')
  if cjk/max(1,len(text))<.2:reasons.append('predominantly_non_chinese')
  if row['photographicCellRate']>.92 and len(lines)<6:reasons.append('single_photo_without_collage_structure')
  if any(term in text for term in ('课程表','招聘启事','招募令','答题卡','个人简历')):reasons.append('non_journal_document')
  record={**row,'ocrLines':lines,'chineseCharacters':cjk,'ocrText':text,'reviewStatus':'awaiting_visual_review'}
  (rejected if reasons else accepted).append({**record,'reasons':reasons})
 print('OCR candidates',len(accepted),'rejected',len(rejected),flush=True)
 (OUT/'candidate_manifest.json').write_text(json.dumps({'images':accepted,'rejected':rejected,'target':500,'trained':False},ensure_ascii=False,indent=2))
 sheets(accepted)
 print('Review sheets ready',OUT,flush=True)
if __name__=='__main__':main()
