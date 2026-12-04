"""Import local Chinese Plog references with native Vision OCR and explicit curation.

Only manually reviewed journal pages are admitted. OCR estimates text volume;
it does not prove aesthetic quality, license, scene, doodle meaning, or layout
roles. Those annotations stay null unless provided in each image's JSON sidecar.
"""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
from PIL import Image,ImageOps
from backend.expand_training_images import dhash, near_duplicate, atomic_json
HQ=ROOT/'dataset/plog_exemplars_hq'
SUFFIXES={'.png','.jpg','.jpeg','.webp'}

def region_union(boxes):
    edges=sorted({edge for x,y,w,h in boxes for edge in (x,x+w)})
    total=0.
    for left,right in zip(edges,edges[1:]):
        spans=sorted((y,y+h) for x,y,w,h in boxes if x<right and x+w>left)
        end=-float('inf')
        for lo,hi in spans:
            total+=(right-left)*max(0.,hi-max(lo,end));end=max(end,hi)
    return total

def text_blocks(lines):
    groups=[]
    for row in sorted(lines,key=lambda r:(r['box'][0],r['box'][1])):
        x,y,w,h=row['box'];matched=None
        for group in groups:
            gx,gy,gw,gh=group['box']
            horizontal=max(0,min(x+w,gx+gw)-max(x,gx))
            if horizontal/max(.001,min(w,gw))>.5 and -.01<=y-(gy+gh)<=max(.025,h*.9):matched=group;break
        if matched is None:groups.append({'box':[x,y,w,h],'lines':[row['text']]})
        else:
            gx,gy,gw,gh=matched['box'];matched['box']=[min(x,gx),min(y,gy),max(x+w,gx+gw)-min(x,gx),max(y+h,gy+gh)-min(y,gy)]
            matched['lines'].append(row['text'])
    return groups

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,default=HQ/'inbox')
    args=parser.parse_args()
    HQ.mkdir(parents=True,exist_ok=True);args.input.mkdir(parents=True,exist_ok=True)
    existing=json.loads((HQ/'manifest.json').read_text()) if (HQ/'manifest.json').is_file() else {'images':[]}
    accepted=existing['images'];seen={int(r['dhash'],16) for r in accepted};sha={r['sha256'] for r in accepted}
    candidates=sorted(p for p in args.input.rglob('*') if p.suffix.lower() in SUFFIXES and p.is_file())
    ocr={};failures=[]
    if candidates:
        executable=ROOT/'backend/tools/.plog_ocr'
        source=ROOT/'backend/tools/plog_ocr.swift'
        if not executable.exists() or executable.stat().st_mtime<source.stat().st_mtime:
            subprocess.run(['swiftc',str(source),'-O','-o',str(executable)],check=True)
        result=subprocess.run([str(executable),*map(str,candidates)],capture_output=True,text=True,check=True)
        for line in result.stdout.splitlines():
            row=json.loads(line);ocr[row['path']]=row
    for path in candidates:
        reasons=[]
        raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        with Image.open(path) as source:im=ImageOps.exif_transpose(source).convert('RGB')
        h=dhash(im)
        if digest in sha or near_duplicate(h,seen):reasons.append('duplicate')
        if min(im.size)<600:reasons.append('short_edge_below_600px')
        meta=json.loads(path.with_suffix('.json').read_text()) if path.with_suffix('.json').is_file() else {}
        lines=[r for r in ocr.get(str(path),{}).get('lines',[]) if r['confidence']>=.4]
        text=''.join(r['text'] for r in lines)
        chinese=sum('\u4e00'<=c<='\u9fff' for c in text)
        if chinese<25 or chinese/max(1,len(text))<.35:reasons.append('insufficient_chinese_text')
        text_area=region_union([r['box'] for r in lines])
        if not .06<=text_area<=.55:reasons.append('text_area_outside_reference_range')
        if meta.get('human_reviewed') is not True:reasons.append('human_review_required')
        if meta.get('page_type')!='photo_journal':reasons.append('not_verified_photo_journal')
        if not meta.get('source') or not meta.get('usage_basis'):reasons.append('provenance_required')
        if reasons:failures.append({'path':str(path),'reasons':reasons,'ocr':lines});continue
        name=digest[:20]+'.jpg';im.save(HQ/name,'JPEG',quality=95)
        record={'file':name,'sha256':digest,'dhash':f'{h:016x}','width':im.width,'height':im.height,
                'ocrLines':lines,'ocrBlocks':text_blocks(lines),'ocrCharacterCount':len(text),'chineseCharacters':chinese,
                'ocrLineAreaRate':text_area,'annotation':meta,
                'doodleAnnotations':meta.get('doodles'),'stickerAnnotations':meta.get('stickers')}
        accepted.append(record);seen.add(h);sha.add(digest)
    atomic_json(HQ/'manifest.json',{'images':accepted,'count':len(accepted),'rejected':failures,
                'densityDefinition':'Union of OCR line bounding rectangles in normalized coordinates; this measures detected text regions, not glyph ink area.'})
    stats={'verifiedReferenceCount':len(accepted),'target':200,'readyForTraining':len(accepted)>=200,
           'ocrChineseCharacterQuantiles':np.quantile([r['chineseCharacters'] for r in accepted],[.1,.5,.9]).tolist() if accepted else None,
           'ocrTextAreaQuantiles':np.quantile([r['ocrLineAreaRate'] for r in accepted],[.1,.5,.9]).tolist() if accepted else None,
           'textBlockCounts':[len(r.get('ocrBlocks',[])) for r in accepted],
           'annotatedDoodleCount':sum(len(r.get('doodleAnnotations') or []) for r in accepted),
           'annotatedStickerCount':sum(len(r.get('stickerAnnotations') or []) for r in accepted),
           'moodDoodlePairs':[{'mood':r['annotation'].get('mood'),'doodles':r.get('doodleAnnotations')} for r in accepted if r.get('doodleAnnotations')],
           'semanticDoodleAndStickerStatistics':'Human region annotations only; missing fields are null.',
           'rejectedThisRun':len(failures)}
    atomic_json(ROOT/'results/plog_hq_reference_statistics.json',stats)
    print(json.dumps(stats,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
