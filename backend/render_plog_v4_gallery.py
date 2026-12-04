"""Render the independent V4 gallery; never starts training or a web service."""
from pathlib import Path
import hashlib
import copy
import json
import sys
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.models.plog_v4_composer import PlogV4Composer, FONT_DIR, FONTS, validate_page_report, sky_candidate, seeded_rng


def protected_hashes():
    paths=list((ROOT/'backend/models').glob('*.py'))+list((ROOT/'backend').glob('train*.py'))+list((ROOT/'checkpoints').glob('*'))
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths if p.is_file() and p.name!='plog_v4_composer.py'}


def main():
    before=protected_hashes()
    out=ROOT/'results/plog_v4/gallery';out.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/'dataset/multiview_social_benchmark/manifest.json').read_text())
    events=['val_brunch_cafe','val_autumn_park','wiki_sup_beach','portraits_yunet']
    counts=[3,4,5,6]
    for previous in out.glob('*.png'):
        previous.unlink()
        previous.with_suffix('.json').unlink(missing_ok=True)
    composer=PlogV4Composer(out/'style_memory.json')
    composer.memory={}  # Reproducible gallery session; engine persistence remains supported.
    coverage=[['dark_handwritten','polaroid_diary','blur_staggered'],
              ['paper_scrapbook','calendar_grid','postcard_cluster'],
              ['sky_editorial','diagonal_memory','paper_scrapbook'],
              ['dark_handwritten','calendar_grid','polaroid_diary']]
    reports=[];previews=[]
    started=time.perf_counter()
    for group,(event,count) in enumerate(zip(events,counts)):
        if event=='portraits_yunet':
            import cv2
            detector=cv2.FaceDetectorYN.create(str(ROOT/'checkpoints/face_detection_yunet_2023mar.onnx'),'',(320,320),.8,.3)
            candidates=[]
            for key in ['wiki_people_graduation_group','wiki_people_campus_students','wiki_people_friends_dinner','wiki_birthday_party']:
                found=[]
                for row in manifest['train'].get(key,[]):
                    image=Image.open(row['path']).convert('RGB')
                    sample=image.copy();sample.thumbnail((1000,1000))
                    detector.setInputSize(sample.size)
                    _,detections=detector.detect(cv2.cvtColor(np.asarray(sample),cv2.COLOR_RGB2BGR))
                    boxes=[]
                    if cv2.cvtColor(np.asarray(sample),cv2.COLOR_RGB2HSV)[:,:,1].mean()<22:continue
                    for face_box in ([] if detections is None else detections):
                        x,y,w,h=face_box[:4];sw,sh=sample.size
                        x0=max(0,(x-w*.15)/sw);y0=max(0,(y-h*.20)/sh)
                        x1=min(1,(x+w*1.15)/sw);y1=min(1,(y+h*1.12)/sh)
                        boxes.append((x0,y0,x1-x0,y1-y0))
                    method='YuNet confidence >= 0.8' 
                    clear=[b for b in boxes if b[2]*image.width>=35 and b[3]*image.height>=35]
                    if len(clear)>=2 and 'yunet' in method.lower():
                        found.append(row)
                        composer.analysis[str(Path(row['path']))]=(boxes,method)
                    if len(found)>=count:break
                if len(found)>=3:
                    candidates=found;break
            if len(candidates)<3:raise RuntimeError('No verified multi-face portrait group')
            count=min(count,len(candidates));rows=candidates
        else:rows=list(manifest['val'][event])
        if event=='wiki_sup_beach':
            rows.sort(key=lambda row:sky_candidate([Image.open(row['path']).convert('RGB')]) is None)
        paths=[];seen=set()
        for row in rows:
            p=Path(row['path'])
            if not p.is_absolute():p=ROOT/p
            if not p.exists():continue
            sha=hashlib.sha256(p.read_bytes()).hexdigest()
            if sha in seen:continue
            seen.add(sha);paths.append(p)
            if len(paths)==count:break
        if len(paths)!=count:raise RuntimeError(f'Insufficient genuine photos: {event}')
        for version in range(3):
            # Choose a sampled seed that exercises each required art direction.
            # No style is forced into the compositor; every accepted draw uses its router.
            key=hashlib.sha256('|'.join(sorted(map(str,paths))).encode()).hexdigest()
            images=[Image.open(p).convert('RGB') for p in paths]
            for sampled_seed in range(1000):
                trial=copy.deepcopy(composer);trial.memory_path=None
                selected,_=trial.choose(key,images,seeded_rng(key+str(sampled_seed)))
                if selected==coverage[group][version]:break
            else:raise RuntimeError('Coverage style could not be sampled')
            im,report=composer.compose(paths,out/f'{group+1:02d}_{event}_{version+1}.png',seed=sampled_seed)
            report['sampledSeed']=sampled_seed
            report['gallerySampling']='coverage-directed rejection sampling; fresh session'
            report['event']=event;report['version']=version+1
            report['validation']=validate_page_report(report)
            reports.append(report);previews.append(im)
            print(json.dumps({k:report[k] for k in ['event','style','background','chineseCount','textAreaRate','faceOcclusionRate','renderMs']},ensure_ascii=False),flush=True)
    cellw,cellh=450,650
    sheet=Image.new('RGB',(cellw*3,cellh*4),(223,220,212));d=ImageDraw.Draw(sheet)
    face=ImageFont.truetype(str(FONT_DIR/FONTS['body']),15)
    for i,(im,r) in enumerate(zip(previews,reports)):
        x=(i%3)*cellw;y=(i//3)*cellh
        sheet.paste(im.resize((450,600),Image.Resampling.LANCZOS),(x,y))
        d.text((x+8,y+603),r['style']+f" · 中文 {r['chineseCount']} 字",font=face,fill=(40,40,37))
        d.text((x+8,y+625),f"文字块 {r['textAreaRate']:.1%} · 遮脸 {r['faceOcclusionRate']:.1%}",font=face,fill=(40,40,37))
    sheetpath=ROOT/'results/plog_v4/v4_gallery_sheet.jpg';sheet.save(sheetpath,quality=94)
    unique=[len({r['style'] for r in reports if r['event']==event})/3 for event in events]
    changed=[p for p,h in before.items() if protected_hashes().get(p)!=h]
    summary={'pageCount':len(reports),'averageTextAreaRate':float(np.mean([r['textAreaRate'] for r in reports])),
             'maxFaceOcclusionRate':max(r['faceOcclusionRate'] for r in reports),'withinGroupStyleUniqueRate':float(np.mean(unique)),
             'meanRenderMs':float(np.mean([r['renderMs'] for r in reports])),'textTargetPassedCount':sum(r['textTargetPassed'] for r in reports),
             'uniqueStyles':sorted({r['style'] for r in reports}),'elapsedSeconds':time.perf_counter()-started,
             'protectedFilesChanged':changed,'protectedSha256':before,'reports':reports}
    (out/'gallery_report.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k not in ('reports','protectedSha256')},ensure_ascii=False,indent=2))
    if changed:raise RuntimeError('Protected files changed')


if __name__=='__main__':main()
