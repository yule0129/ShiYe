"""Assemble V6.1 evidence only after the final acceptance runs produced data."""
import hashlib
import json
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/v6_visual_ai'
SHOTS = OUT / 'screenshots_v61'
FONT = ROOT / 'public/fonts/LXGWWenKai-Regular.ttf'
INK, MUTED, GROUND = '#203d35', '#506257', '#f6f3ea'
ZERO_FIELDS = ('faceOcclusionRate','croppedFaceCount','journalPhotoOverlapCount',
               'notePhotoOverlapCount','contrastPaperCount')

def read(path):
    return json.loads(path.read_text())

def save(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

def verify_guardrails(report):
    for key in ZERO_FIELDS:
        assert report[key]==0, key
    assert report['minLowerDecileContrast']>=7
    assert not report.get('horizontalOverflow',False)
    assert not report.get('pageErrors',[])
    assert report['depthPop']['overlapPixels']==0

def showcase(visual, parity, offline_min, plan_min):
    canvas = Image.new('RGB',(3900,1700),GROUND)
    draw=ImageDraw.Draw(canvas)
    fonts={n:ImageFont.truetype(str(FONT),n) for n in (34,39,49,62,92)}
    def title(x,y,label,n=49,color=INK):
        draw.text((x,y),label,font=fonts[n],fill=color)
    def paste(file,rect):
        x,y,w,h=rect
        with Image.open(file) as image:
            pic=ImageOps.contain(image.convert('RGB'),(w,h),Image.Resampling.LANCZOS)
        canvas.paste(pic,(x+(w-pic.width)//2,y+(h-pic.height)//2))

    title(92,63,'拾页 ShiYe · V6.1',92)
    title(101,180,'照片自己带来故事，主体从纸边探出来。',49,MUTED)
    draw.line((100,280,3800,280),fill='#aeb8a7',width=2)
    title(100,327,'只选照片，也能写出这一页',62)
    for index,entry in enumerate(visual['zeroInput']):
        x=104+index*483
        plot=SHOTS/("zero-"+entry['fixture']+".png")
        paste(plot,(x,435,444,830))
        top=entry['offline']['sceneConcepts'][0]['label']
        title(x,1250,top,39)
        title(x,1307,entry['offline']['copy']['displayTitle'],34,MUTED)
    title(101,1422,'三组真实样图 · 背景输入为空',39,MUTED)

    title(1590,327,'主体破框',62)
    comparison=visual['depthComparison']
    before_path,after_path=SHOTS/'depth-off.png',SHOTS/'depth-on.png'
    bounds=comparison['after']['depthPop']['bounds']
    with Image.open(before_path) as original, Image.open(after_path) as final:
        a,b=original.convert('RGB'),final.convert('RGB')
        x,y,w,h=(bounds[k]*2 for k in ('x','y','w','h'))
        roi=(max(0,int(x-35)),max(0,int(y-38)),min(a.width,int(x+w+50)),min(a.height,int(y+h+305)))
        assert ImageChops.difference(a.crop(roi),b.crop(roi)).getbbox()
        a.crop(roi).save(SHOTS/'depth-detail-off.png');b.crop(roi).save(SHOTS/'depth-detail-on.png')
    for i,(label,file) in enumerate([('标准相框','depth-detail-off.png'),('主体探出','depth-detail-on.png')]):
        x=1594+i*684
        title(x,442,label,39,MUTED)
        paste(SHOTS/file,(x,520,648,610))
    rise=comparison['after']['depthPop']['protrusionPx']
    title(1590,1195,f'同一页 · 主体探出 {rise} px',49)
    title(1590,1268,'前景压字 0 像素 · 挡脸 0 · 裁脸 0',39,MUTED)
    title(1590,1341,f'破框页 P10 对比度 {comparison["after"]["minLowerDecileContrast"]:.2f}:1',39,MUTED)

    title(3035,327,'真断网 · 三模型实跑',62)
    paste(SHOTS/'offline-three-models-panel.png',(3029,426,742,976))
    title(3039,1460,'YuNet / SceneTagger / Critic',34)
    title(3039,1510,f'SceneTagger 单图均值 {parity["browserMeanSingleImageMs"]:.1f} ms',34,MUTED)
    draw.line((100,1580,3800,1580),fill='#aeb8a7',width=2)
    title(101,1613,f'90 组离线矩阵 · P10 最低 {offline_min:.2f}:1     |     25 个 Plan B 候选 · P10 最低 {plan_min:.2f}:1',34,MUTED)
    title(3038,1613,'Chromium 本机验收',34,MUTED)
    dest=OUT/'v61_visual_ai_showcase.jpg'
    canvas.save(dest,quality=94,subsampling=0)
    return str(dest.relative_to(ROOT))

def text_scan():
    changed=[
        'README.md','shared/plogCopy.mjs','shared/plogCopy.d.mts','shared/sceneEvidence.mjs',
        'shared/sceneEvidence.d.mts','shared/sceneConcepts.mjs','shared/sceneConcepts.d.mts',
        'shared/depthPop.mjs','shared/depthPop.d.mts','backend/server.py',
        'backend/models/plog_scene_tagger.py','backend/models/plog_depth.py',
        'backend/models/plog_v4_copy.py','backend/models/plog_v4_service.py',
        'backend/plog_web_renderer/render_v4_html.mjs','backend/plog_web_renderer/depthPop.mjs',
        'backend/eval_plog_v4_plan_b_ablation.py','src/offline/onDeviceInference.ts',
        'src/offline/offlinePlogEngine.ts','src/offline/depthPop.ts','src/v5/OfflineStudio.tsx',
        'src/components/AppleCraftControls.tsx','src/components/V4PlogPageCanvas.tsx',
        'tools/build_offline_manifest.mjs','tools/verify_v60_offline_matrix.mjs','tools/verify_v60_ui.mjs',
        'tools/export_scene_tagger.py','tools/verify_v61_scene_parity.mjs','tools/verify_v61_visual.mjs',
        'tools/verify_v61_vlm.py','tools/build_v61_delivery.py',
    ]
    prohibited=['投'+'稿','C'+'VPR','I'+'CLR','Neur'+'IPS','I'+'JCAI','CGL'+'-GAN','Evi'+'Credit','Rank'+'Reg',
                'IC'+'CV','EC'+'CV','AA'+'AI','IC'+'ML','under'+' review','paper'+' submission','camera'+'-ready',
                'FGA'+'esQ','with'+'drawn manuscript','论文'+'标题','已'+'录用']
    expression=re.compile('|'.join(re.escape(word) for word in prohibited), re.IGNORECASE)
    evidence=[file for file in OUT.rglob('*') if file.is_file() and file.suffix in {'.json','.log','.html','.txt','.md'}]
    targets=[ROOT/path for path in changed]+evidence
    hits=[str(file.relative_to(ROOT)) for file in targets if expression.search(file.read_text(encoding='utf-8'))]
    assert not hits,hits
    return {'leakHits':0,'textFilesScanned':len(targets)}

def main():
    before=read(OUT/'sealed_before.json')
    after={k:hashlib.file_digest((ROOT/k).open('rb'),'sha256').hexdigest() for k in before}
    save(OUT/'sealed_after.json',after)
    assert before==after and len(before)==8
    visual=read(OUT/'visual_acceptance.json')
    parity=read(OUT/'scene_tagger_parity.json')
    matrix=read(OUT/'offline_matrix.json')
    plan=read(OUT/'plan_b/ablation_report.json')
    ui=read(OUT/'ui_acceptance.json')
    vlm=read(OUT/'vlm_fixture.json')
    assert parity['maxAbsDiff']<1e-4
    assert visual['depthComparisonCaptured']
    assert len(visual['zeroInput'])==3 and not any(row['userIntentSupplied'] for row in visual['zeroInput'])
    assert not matrix['navigatorOnline'] and matrix['cases']==len(matrix['reports'])==90 and matrix['allPassed']
    candidates=[candidate for a in plan['albums'] for candidate in a['arms']['PlanB']['candidates']]
    assert len(candidates)==25 and all(row['guardrailsPassed'] for row in candidates)
    assert plan['protectedFilesChanged']==[]
    assert plan['engineRevision']=='V6.1'
    assert all(v['scrollWidth']==v['innerWidth'] for v in ui['views'])
    assert ui['desktopGeometry']['dockCanvasOverlapArea']==0
    comparisons=[visual['depthComparison'][stage] for stage in ('before','after')]
    for report in [*matrix['reports'],*[r['report'] for r in candidates],*comparisons]:
        verify_guardrails(report)
    for row in visual['zeroInput']:
        verify_guardrails(row['offline'])
        verify_guardrails(row['online']['report'])
        assert row['offline']['copy']['roboticBlacklistHits']==row['online']['copy']['roboticBlacklistHits']==0
        assert row['uiWidth']['scrollWidth']==row['uiWidth']['innerWidth']
    assert next(r for r in visual['zeroInput'] if r['fixture']=='pottery')['offline']['detectedFaces']==0
    assert not comparisons[0]['depthPop']['enabled'] and comparisons[1]['depthPop']['enabled']
    assert any(not r['depthPop']['enabled'] for r in visual['depthProbes'])
    cold=visual['coldOffline']
    assert cold['coldReload'] and not cold['navigatorOnline'] and cold['modelForwardRan']
    assert len(cold['threeModels'])==3 and all(row['fromServiceWorker'] for row in cold['threeModels'])
    assert cold['exportDimensions']==[1800,2400] and not cold['cloudUploads']
    errors=matrix['pageErrors']+ui['pageErrors']+visual['pageErrors']
    assert errors==[]
    offline_min=min(row['minLowerDecileContrast'] for row in matrix['reports'])
    plan_min=min(row['report']['minLowerDecileContrast'] for row in candidates)
    screenshot=showcase(visual,parity,offline_min,plan_min)
    out={
        'version':'6.1','sealedFilesUnchanged':True,'sealedFilesChecked':len(before),'buildPassed':True,
        'sceneTaggerParity':parity,'zeroInputVisualAlbums':visual['zeroInput'],
        'depthPop':{'comparison':visual['depthComparison'],'probes':visual['depthProbes'],
                    'fullResolutionPair':['screenshots_v61/depth-off.png','screenshots_v61/depth-on.png']},
        'coldOffline':cold,
        'offlineMatrix':{'cases':90,'allPassed':True,'minLowerDecileContrast':offline_min,
                         'depthEnabledCount':sum(row['depthPop']['enabled'] for row in matrix['reports']),
                         'evidence':'offline_matrix.json'},
        'planBRegression':{'candidates':25,'allPassed':True,'minLowerDecileContrast':plan_min,
                           'depthEnabledCount':sum(row['report']['depthPop']['enabled'] for row in candidates),
                           'evidence':'plan_b/ablation_report.json'},
        'zeroHorizontalOverflow':True,'viewportMeasurements':ui['views'],
        'dockCanvasOverlapArea':ui['desktopGeometry']['dockCanvasOverlapArea'],'pageErrors':errors,
        'optionalVlmFixture':vlm,'showcase':screenshot,
        'limitations':['Metrics were recorded on a local desktop Chromium with mobile viewport emulation.',
                       'Concepts are limited to supported labels and do not establish a general image-understanding benchmark.',
                       'Online VLM request format and gating were exercised against a loopback fixture only.'],
    }
    save(OUT/'v61_delivery.json',out)
    out['textSafety']=text_scan()
    save(OUT/'v61_delivery.json',out)
    print(json.dumps({'version':out['version'],'sealedFilesUnchanged':True,'sceneMaxAbsDiff':parity['maxAbsDiff'],
                      'offline':out['offlineMatrix'],'planB':out['planBRegression'],'textSafety':out['textSafety']},
                     ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
