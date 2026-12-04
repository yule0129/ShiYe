"""Prepare auditable modern Plog references; never modifies model weights."""
from __future__ import annotations
import argparse, collections, hashlib, json, math, re, shutil, subprocess, zipfile
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
HQ=ROOT/'dataset/plog_exemplars_hq'
REVIEW=ROOT/'results/plog_v2/corpus_review'

def fingerprint(im):
    a=np.asarray(im.convert('L').resize((9,8)));h=0
    for b in (a[:,1:]>a[:,:-1]).flat:h=(h<<1)|int(b)
    return h

def photo_regions(im):
    im=im.copy();im.thumbnail((540,720));rgb=np.asarray(im);g=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    edges=cv2.Canny(g,55,150);contours,_=cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for c in contours:
        x,y,w,h=cv2.boundingRect(c)
        if .015< w*h/g.size <.65 and w>30 and h>30 and .25<w/h<4:
            p=cv2.approxPolyDP(c,.025*cv2.arcLength(c,True),True)
            if 4<=len(p)<=8 and not any(abs(x-a)+abs(y-b)+abs(w-cw)+abs(h-ch)<25 for a,b,cw,ch in boxes):boxes.append((x,y,w,h))
    return len(boxes)

def prepare(archive):
    HQ.mkdir(exist_ok=True);REVIEW.mkdir(parents=True,exist_ok=True)
    raw=HQ/'xhs_raw';raw.mkdir(exist_ok=True)
    prior=ROOT/'results/candidates_zip_review/inventory.json'
    inventory={r['original']:r for r in json.loads(prior.read_text())['images']} if prior.exists() else {}
    rows=[];notes={};z=zipfile.ZipFile(archive)
    for f in z.infolist():
        if not f.filename.endswith('.md'):continue
        txt=z.read(f).decode('utf-8-sig');parent=str(Path(f.filename).parent)
        def get(label):
            m=re.search(r'\*\*'+label+r'\*\*\s*[：:]\s*([^\r\n]+)',txt)
            return m[1].strip().strip('`') if m else ''
        likes_text=get('点赞数量');match=re.fullmatch(r'([\d,.]+)([万千wWkK]?)',likes_text)
        likes=int(float(match[1].replace(',',''))*{'万':10000,'千':1000,'w':10000,'k':1000}.get(match[2].lower(),1)) if match else None
        notes[parent]={'note_id':get('作品ID'),'title':get('作品标题'),'tags':get('作品标签').split(),'likes':likes,'likesSourceText':likes_text,'likesRounded':bool(match and match[2]),
                       'author_id':get('作者ID'),'source':'xiaohongshu_user_provided','sourceUrl':'https://www.xiaohongshu.com/explore/'+get('作品ID')}
        d=raw/(get('作品ID') or hashlib.sha256(parent.encode()).hexdigest()[:24]);d.mkdir(exist_ok=True)
        (d/'source.md').write_text(txt)
    for f in z.infolist():
        ext=Path(f.filename).suffix.lower();parent=str(Path(f.filename).parent)
        if ext not in {'.jpg','.jpeg','.png','.heic','.webp'} or parent not in notes:continue
        meta=notes[parent];number=re.search(r'_(\d+)\.[^.]+$',f.filename);idx=number[1] if number else str(len(rows))
        d=raw/(meta['note_id'] or hashlib.sha256(parent.encode()).hexdigest()[:24]);target=d/f'{idx}.jpg'
        if not target.exists():
            old=inventory.get(f.filename)
            if old and Path(old['path']).is_file():src=Path(old['path'])
            else:
                src=d/f'original_{idx}{ext}';src.write_bytes(z.read(f))
                if ext=='.heic':
                    converted=d/f'converted_{idx}.jpg';subprocess.run(['sips','-s','format','jpeg',str(src),'--out',str(converted)],check=True,capture_output=True);src=converted
            with Image.open(src) as im:ImageOps.exif_transpose(im).convert('RGB').save(target,quality=95)
        rows.append({**meta,'id':f"xhs_{meta['note_id']}_{idx}",'path':str(target),'group':meta['note_id'],'originalArchivePath':f.filename})
    print('XHS photos',len(rows),'notes',len(notes),flush=True)
    # Canva candidates enter only when the previous contact-sheet review accepted them.
    canva=ROOT/'results/hq_exemplar_review/candidate_manifest.json';visual=ROOT/'results/hq_exemplar_review/visual_review.json'
    decisions=json.loads(visual.read_text()) if visual.exists() else {}
    if canva.exists():
        for r in json.loads(canva.read_text())['images']:
            if decisions.get(r['templateId'],{}).get('decision')=='accept':
                rows.append({**r,'id':'canva_'+r['templateId'],'source':'canva_public_preview','group':r.get('sourceTemplateId',r['templateId']),
                             'likes':None,'note_id':None,'author_id':None,'title':'','tags':[], 'visualReview':'accepted_contact_sheet'})
    cache_path=REVIEW/'ocr_cache.json';cache=json.loads(cache_path.read_text()) if cache_path.exists() else {}
    executable=Path('/tmp/shiye-plog-ocr')
    if not executable.exists():subprocess.run(['swiftc',str(ROOT/'backend/tools/plog_ocr.swift'),'-O','-o',str(executable)],check=True)
    missing=[r for r in rows if r['id'] not in cache]
    for start in range(0,len(missing),24):
        batch=missing[start:start+24];result=subprocess.run([str(executable),*[r['path'] for r in batch]],check=True,capture_output=True,text=True,timeout=240)
        parsed={d['path']:d for d in map(json.loads,result.stdout.splitlines())}
        for r in batch:cache[r['id']]=parsed[r['path']]
        cache_path.write_text(json.dumps(cache,ensure_ascii=False));print('OCR',min(start+24,len(missing)),'/',len(missing),flush=True)
    review_file=HQ/'visual_review.json'
    visual_decisions=json.loads(review_file.read_text()) if review_file.exists() else {}
    keep=[];rejected=[];hashes=[];seen=set()
    for r in rows:
        with Image.open(r['path']) as im:
            im=im.convert('RGB');h=fingerprint(im);regions=photo_regions(im);width,height=im.size
        sha=hashlib.sha256(Path(r['path']).read_bytes()).hexdigest();ocr=cache[r['id']]
        lines=[line for line in ocr.get('lines',[]) if line['confidence']>=.4];txt=''.join(l['text'] for l in lines)
        reasons=[]
        if visual_decisions.get(r['id'],{}).get('decision')=='reject':reasons.append('visual_review_rejected')
        if re.search(r'教程|步骤|\bstep\b',r['title'],re.I):reasons.append('tutorial_post')
        if min(width,height)<360 or not .55<=width/height<=1.25:reasons.append('resolution_or_page_aspect')
        if sha in seen or any((h-v).bit_count()<=5 for v in hashes):reasons.append('exact_or_near_duplicate')
        if len(lines)==0:reasons.append('no_detected_text')
        if regions<2 and len(lines)<5:reasons.append('insufficient_collage_structure')
        if re.search(r'招聘|招募|限时抢购|新品上市|低碳环保|扫码报名',txt):reasons.append('commercial_or_information_poster')
        if any(s in txt for s in ('一键同款','保存图片','拼贴构图教程','步骤一','第一步')):reasons.append('tutorial_or_app_capture')
        record={**r,'width':width,'height':height,'sha256':sha,'dhash':f'{h:016x}','photoRegions':regions,'ocrLines':lines,'ocrText':txt,
                'trainingApproved':visual_decisions.get(r['id'],{}).get('decision')=='accept','reviewStatus':'accepted_contact_sheet' if visual_decisions.get(r['id'],{}).get('decision')=='accept' else 'pending_visual_review'}
        if reasons:rejected.append({**record,'reasons':reasons})
        else:keep.append(record);hashes.append(h);seen.add(sha)
    # Author-group partition is stricter than note partition. Union near duplicates
    # before partitioning, even those deduplicated out, so no duplicate family leaks.
    all_records=keep+rejected;parent={r['id']:r['id'] for r in all_records}
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    def union(a,b):parent[find(a)]=find(b)
    groups={}
    for r in all_records:
        key=(r['source'],r.get('author_id') or r['group'])
        if key in groups:union(r['id'],groups[key])
        else:groups[key]=r['id']
    for i,r in enumerate(all_records):
        for q in all_records[:i]:
            if (int(r['dhash'],16)^int(q['dhash'],16)).bit_count()<=5:union(r['id'],q['id'])
    components=collections.defaultdict(list)
    for r in keep:components[find(r['id'])].append(r)
    split_counts=collections.Counter();target={'train':.8,'val':.1,'test':.1}
    for key,component in sorted(components.items(),key=lambda kv:hashlib.sha256(kv[0].encode()).hexdigest()):
        split=min(target,key=lambda s:split_counts[s]/(target[s]*len(keep)))
        for r in component:
            r['split']=split;r['splitGroup']=key
            dst=HQ/'clean_plogs'/split/(r['id']+'.jpg');dst.parent.mkdir(parents=True,exist_ok=True)
            if not dst.exists():shutil.copy2(r['path'],dst)
            r['rawPath']=r['path'];r['path']=str(dst)
        split_counts[split]+=len(component)
    manifest={'schemaVersion':2,'images':keep,'rejected':rejected,'splitCounts':dict(split_counts),'splitProtocol':'author/source connected components including all near-duplicate families; deterministic 80/10/10 targets','userApprovalPending':True,'trainingRun':False,'archive':str(archive),'noteMetadataCount':len(notes)}
    (HQ/'clean_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    from backend import collect_modern_plog_previews as c
    c.OUT=REVIEW;c.sheets([{**r,'templateId':r['id'],'textureCellCount':r['photoRegions'],'chineseCharacters':sum('\u4e00'<=ch<='\u9fff' for ch in r['ocrText'])} for r in keep])
    shutil.copy2(REVIEW/'page_01.jpg',ROOT/'results/hq_clean_plogs_preview.jpg')
    print('Kept',len(keep),'rejected',len(rejected),'split',dict(split_counts),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,default=ROOT/'candidates.zip');prepare(p.parse_args().archive)
