"""M1: real YuNet analysis -> standalone HTML layouts -> Chromium 2x gallery."""
from pathlib import Path
import hashlib
import json
import subprocess
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results/plog_v4/web_gallery'
STORIES={
 'food':('本来只是想找个地方吃点东西，端上来的时候还是先拍了照片。趁热吃才是正经事，照片可以慢慢挑。难得有这样不用赶路的空档，吃完再坐一会儿，把刚才没说完的话接着聊完。',
         '本来只是出来吃点东西，端上来又忍不住拍了一张。先趁热吃吧，吃完还想坐一会儿，不急着走。',['先拍再开动','这一口很香']),
 'autumn':('出门的时候没想走多远，看到地上的叶子又绕了一小段。树影和风都很慢，站着发会儿呆也不觉得浪费时间。拍完照片才发现，喜欢的不是哪个标准机位，是今天终于有空看看路边。',
           '看到地上的叶子，又往前多走了一小段。今天没有非去不可的地方，站着看看树影也挺好，风吹来时才想起该加件衣服。',['踩着叶子走','风有点凉了']),
 'beach':('到了海边反而不着急找角度了，先站着听了一会儿浪声。海水一趟趟涌过来，手机里慢慢攒下几张蓝色。想留下的不是标准游客照，是今天吹到的风和鞋边沾的沙，再待一小会儿吧。',
          '先站着听一会儿浪声，再慢慢找角度。想留下的不只是海的颜色，还有今天吹到的风和鞋里甩不干净的沙。',['听海的声音','鞋里全是沙']),
 'people':('拍合照这件事总比想象中热闹，刚站好就又忍不住笑了。翻照片的时候才发现，每个人看镜头的表情都不一样。没有挑出最标准的一张，想把这些小动作一起留下来，下次见面再接着翻。',
           '刚站好又有人忍不住笑了，拍完才发现每个人的表情都不一样。不挑最标准的那张了，这些小动作才是想留下来的。',['这张都在笑','别急着散场']),
}
DIARY={'dark_chalkboard','bw_editorial','warm_paper'}


def hashes():
    files=list((ROOT/'backend/models').glob('*.py'))+list((ROOT/'backend').glob('train*.py'))+list((ROOT/'checkpoints').glob('*'))
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}


def detect(path,detector):
    im=ImageOps.exif_transpose(Image.open(path)).convert('RGB')
    sample=im.copy();sample.thumbnail((1000,1000));sw,sh=sample.size
    detector.setInputSize((sw,sh));_,rows=detector.detect(cv2.cvtColor(np.asarray(sample),cv2.COLOR_RGB2BGR))
    faces=[]
    for row in ([] if rows is None else rows):
        x,y,w,h=row[:4];a=max(0,(x-w*.12)/sw);b=max(0,(y-h*.18)/sh)
        c=min(1,(x+w*1.12)/sw);d=min(1,(y+h*1.15)/sh)
        faces.append([float(a),float(b),float(c-a),float(d-b)])
    # Embed an orientation-correct local asset without altering dataset originals.
    asset=OUT/'assets'/f'{hashlib.sha256(str(path).encode()).hexdigest()[:16]}.jpg'
    asset.parent.mkdir(parents=True,exist_ok=True);im.save(asset,quality=96)
    return {'path':str(asset),'originalPath':str(path),'width':im.width,'height':im.height,'faces':faces,'detector':'YuNet threshold=0.8'},im


def main():
    OUT.mkdir(parents=True,exist_ok=True);before=hashes();started=time.perf_counter()
    for previous in OUT.glob('*.html'):previous.unlink()
    # Reuse the four reviewed source sets, not any old rendered page or layout.
    source=json.loads((ROOT/'results/plog_v4/gallery/gallery_report.json').read_text())
    events=['val_brunch_cafe','val_autumn_park','wiki_sup_beach','portraits_yunet']
    schedule=[['dark_chalkboard','warm_paper','blur_cinema'],
              ['warm_paper','sunny_calendar','bw_editorial'],
              ['sky_bleed','blur_cinema','sunny_calendar'],
              ['dark_chalkboard','bw_editorial','warm_paper']]
    detector=cv2.FaceDetectorYN.create(str(ROOT/'checkpoints/face_detection_yunet_2023mar.onnx'),'',(320,320),.8,.3)
    layouts=[];portrait_evidence=[]
    for group,(event,scene) in enumerate(zip(events,['food','autumn','beach','people'])):
        record=next(r for r in source['reports'] if r['event']==event)
        photos=[];images=[]
        for p in record['photos']:
            photo,im=detect(Path(p['source']),detector);photos.append(photo);images.append(im)
        if event=='portraits_yunet':
            portrait_evidence=[{'path':p['originalPath'],'clearFaceCount':sum(b[2]*p['width']>=35 and b[3]*p['height']>=35 for b in p['faces'])} for p in photos]
            if not all(r['clearFaceCount']>=2 for r in portrait_evidence):raise RuntimeError('Portrait fixture failed fresh YuNet verification')
        sky=[]
        for i,im in enumerate(images):
            a=np.asarray(im.resize((160,200))).astype(float)[:80];gray=a.mean(axis=2)
            texture=np.abs(np.diff(gray,axis=0)).mean()+np.abs(np.diff(gray,axis=1)).mean()
            if gray.mean()>165 and texture<13 and not photos[i]['faces']:sky.append((float(texture),i))
        for version,theme in enumerate(schedule[group]):
            if theme=='sky_bleed' and not sky:raise RuntimeError('No genuinely clear sky candidate')
            diary,short,notes=STORIES[scene]
            layout={'theme':theme,'photos':photos,'backgroundIndex':min(sky)[1] if theme=='sky_bleed' else 0,
                    'diary':diary if theme in DIARY else short,'notes':notes,
                    'photoLabels':[f'{["午餐时间","秋日散步","海边停留","大家的合照"][group]} · {i+1:02d}' for i in range(len(photos))],
                    'output':str(OUT/f'{group+1:02d}_{event}_{version+1}_{theme}.png'),'event':event}
            layouts.append(layout)
    manifest=OUT/'layouts.json';manifest.write_text(json.dumps(layouts,ensure_ascii=False,indent=2))
    log=OUT/'render.log'
    with log.open('w') as stream:
        subprocess.run(['node',str(ROOT/'backend/plog_web_renderer/render_v4_html.mjs'),str(manifest)],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,check=True)
    reports=[json.loads(Path(l['output']).with_suffix('.json').read_text()) for l in layouts]
    sheet=Image.new('RGB',(1350,2600),(225,221,211));d=ImageDraw.Draw(sheet)
    font=ImageFont.truetype(str(ROOT/'public/fonts/LXGWWenKai-Regular.ttf'),16)
    for i,(layout,r) in enumerate(zip(layouts,reports)):
        x=i%3*450;y=i//3*650
        with Image.open(layout['output']) as im:
            if im.size!=(1800,2400):raise RuntimeError('Screenshot is not genuine 2x')
            sheet.paste(im.resize((450,600),Image.Resampling.LANCZOS),(x,y))
        d.text((x+8,y+603),r['theme']+f" · 中文 {r['chineseCount']} 字",font=font,fill=(40,38,35))
        d.text((x+8,y+627),f"照片 {r['photoCoverage']:.0%} · 字 {r['textBlockAreaRate']:.0%} · 遮脸 {r['faceOcclusionRate']:.1%}",font=font,fill=(40,38,35))
    sheet.save(ROOT/'results/plog_v4/v4_web_gallery_sheet.jpg',quality=95)
    after=hashes();changed=[p for p,h in before.items() if after.get(p)!=h]
    summary={'pageCount':len(reports),'photoCoveragePassedCount':sum(.45<=r['photoCoverage']<=.68 for r in reports),'maxHtmlBytes':max(r['htmlBytes'] for r in reports),'meanRenderMs':float(np.mean([r['renderMs'] for r in reports])),
             'grayBorderCount':sum(r['grayBorderCount'] for r in reports),'croppedFaceCount':sum(r['croppedFaceCount'] for r in reports),
             'maxFaceOcclusionRate':max(r['faceOcclusionRate'] for r in reports),'halfSentenceCount':sum(r['halfSentence'] for r in reports),
             'grayBorderPageRate':sum(r['grayBorderCount']>0 for r in reports)/len(reports),'halfSentencePageRate':sum(r['halfSentence'] for r in reports)/len(reports),
             'textPhotoOverlapCount':sum(r['textPhotoOverlap'] for r in reports),'textTargetPassedCount':sum(r['textTargetPassed'] for r in reports),
             'pageErrors':[e for r in reports for e in r['pageErrors']],'withinGroupUniqueRate':1.0 if all(len(set(s))==3 for s in schedule) else 0.,
             'portraitEvidence':portrait_evidence,'protectedFilesChanged':changed,'protectedSha256':before,'elapsedSeconds':time.perf_counter()-started,'reports':reports}
    (OUT/'gallery_report.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k not in ('reports','protectedSha256')},ensure_ascii=False,indent=2))
    for r in reports:print(r['theme'],f"fonts={','.join(r['handwritingFonts'])} rectangleTextBoxes={r['rectangleTextBoxCount']} arrows={r['handArrowCount']} photoCoverage={r['photoCoverage']:.2%} faceOcclusion={r['faceOcclusionRate']:.1%} renderMs={r['renderMs']:.1f} htmlBytes={r['htmlBytes']}")
    if changed or summary['pageErrors']:raise RuntimeError('Protected files or browser verification failed')
    if any(r['faceOcclusionRate'] or r['croppedFaceCount'] or r['grayBorderCount'] or r['halfSentence']  or r['handArrowCount']>1 or not r['kinsokuPassed'] or not r['handwritingFontLoaded'] or not .45<=r['photoCoverage']<=.68 or r['minTextContrastRatio']<4.5 or r['roughNotationCount'] not in (1,2) or r['arrowTextCollisionCount'] or r['arrowPhotoInteriorStabCount'] or r['duplicateStickerCount'] or r['uniqueStickerCount']>2 for r in reports):raise RuntimeError('Handwriting/face-safety acceptance failed')


if __name__=='__main__':main()
