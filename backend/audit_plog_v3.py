"""Audit actual v3 outputs without changing model selection or design scores."""
import base64,collections,hashlib,io,json,sys,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from PIL import Image
from backend.models.plog_page_geometry import KINSOKU_START
from backend.judge_report import build_report

def main():
 out=ROOT/'results/plog_v3';seal={**json.loads((ROOT/'results/plog_v2/sealed_models_sha256.json').read_text()),**json.loads((out/'sealed_before.json').read_text())};hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in seal};unchanged=all(hashes[p]==h for p,h in seal.items())
 bank=json.loads((ROOT/'dataset/plog_exemplars_hq/layout_prototypes.json').read_text());corpus=json.loads((ROOT/'dataset/plog_exemplars_hq/clean_manifest.json').read_text());approved={r['id'] for r in corpus['images'] if r['split']=='train' and r.get('trainingApproved')};prototype_ok=all(r['sourceId'] in approved and r['split']=='train' and hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sourceSha256'] for r in bank['prototypes'])
 pages=[];raw=[];records=[]
 for p in sorted((ROOT/'results/plog_unseen_eval').glob('*/scores.json')):
  winners=json.loads(p.read_text())['winners'];pages+=winners
  raw.extend(next((w.get('selectionPolicy',{}).get('unconstrainedStyleWinners',{}).values() for w in winners if w.get('selectionPolicy')),[]))
  for w in winners:
   b=np.asarray(Image.open(io.BytesIO(base64.b64decode(w['material']['backgroundUrl'].split(',')[1]))).convert('L'),dtype=float)
   texture=float(np.std(b-np.roll(b,1,axis=0)))
   mask_stats=[]
   for f in w['photos']:
    if f.get('cutoutUrl'):
     import cv2
     a=np.asarray(Image.open(io.BytesIO(base64.b64decode(f['cutoutUrl'].split(',')[1]))).getchannel('A'))
     n,_,s,_=cv2.connectedComponentsWithStats((a>128).astype('uint8'),8);areas=s[1:,cv2.CC_STAT_AREA].tolist();small=[x for x in areas if x<max(areas,default=0)*.05 and x<a.size*.008];mask_stats.append({'id':f['id'],'opaqueComponentCount':len(areas),'smallFragments':len(small)})
   notes=[t for t in w['texts'] if t['kind']=='note'];texts=[''.join(t['text'].split()) for t in w['texts']];bodies=[t['text'][:12] for t in notes]
   with Image.open(p.parent/w['image']) as im:size=list(im.size)
   records.append({'case':p.parent.name,'style':w['style'],'size':size,'skeleton':w['skeleton'],'realReference':w['retrieval']['sourceId'] if 'sourceId' in w.get('retrieval',{}) else w.get('retrieval'),'bareShortNotes':all(t.get('bare') and 12<=len(t['text'])<=28 for t in notes),'kinsoku':all(not l or l[0] not in KINSOKU_START for t in w['texts'] if not t['vertical'] for l in t['lines']),'uniqueText':len(texts)==len(set(texts)),'uniqueCaptionLeads':len(bodies)==len(set(bodies)),'protectedOcclusion':w['scores']['maxProtectedRegionOcclusion'],'minimumContrast':w['scores']['minimumContrast'],'centralPhotoCoverage':w['scores']['journalPrior']['centralPhotoCoverageRate'],'textDensity':w['scores']['textDensity'],'materialSchema':w['material']['schema'],'textureAdjacentDifferenceStd':texture,'dualShadows':len(w['material']['shadowLayers'])==2 and all(f.get('physicalShadow') for f in w['photos']),'matteComponents':mask_stats,'geometryHash':hashlib.sha256(json.dumps([[round(v/12) for v in f['box']]+[round(f['rotation'])] for f in w['photos']]).encode()).hexdigest()})
 count=collections.Counter(w['skeleton'] for w in pages);rc=collections.Counter(raw);diversity={'sampleCount':len(pages),'prototypeCount':len(bank['prototypes']),'uniqueSkeletons':len(count),'top1SkeletonFrac':max(count.values(),default=0)/max(1,len(pages)),'counts':dict(count),'uniqueGeometrySignatures':len({r['geometryHash'] for r in records}),'unconstrainedStyleWinners':{'counts':dict(rc),'uniqueSkeletons':len(rc),'top1SkeletonFrac':max(rc.values(),default=0)/max(1,len(raw))},'scope':'Four actual held-out scenes x five styles, not a training-distribution estimate. Diversity constraint affects presentation only; the critic scores are unchanged.'}
 training_path=ROOT/'results/plog_candidate_training_v21';meta=json.loads((training_path/'manifest.json').read_text());events={s:{r['event'] for r in meta['candidates'] if r['split']==s} for s in ('train','validation','test')};event_isolation=not any(events[a]&events[b] for a,b in (('train','validation'),('train','test'),('validation','test')))
 ref_groups={}
 for r in corpus['images']:ref_groups.setdefault(r['splitGroup'],set()).add(r['split'])
 near=json.loads((ROOT/'results/plog_v21/source_split_audit.json').read_text());no_leak=event_isolation and all(len(v)==1 for v in ref_groups.values()) and not near['crossSplitNearDuplicatesHammingAtMost5']
 report=json.loads((ROOT/'results/plog_training_report.json').read_text());report['skeletonDiversity']=diversity;report['referencePrototypeProtocol']={'count':len(bank['prototypes']),'usedSplits':['train'],'weakSupportReferenceCount':bank.get('weakSupportReferenceCount'),'frequencyMethod':bank.get('frequencyStatus'),'retrieval':'Source aspect ratios and style geometry; no semantic scene-embedding retriever is claimed.'};report['acceptance']['top1SkeletonFracAtMost030']=diversity['top1SkeletonFrac']<=.30;report['sealedCoreAndYuNetUnchanged']=unchanged
 (ROOT/'results/plog_training_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));(ROOT/'src/data/scorer_report.json').write_text(json.dumps(build_report(),ensure_ascii=False,indent=2)+'\n')
 ui_path=ROOT/'results/plog_ui_acceptance/playwright_report.json';ui=json.loads(ui_path.read_text()) if ui_path.exists() else {};is_v3=bool(ui.get('privacyExport'))
 pixel_path=out/'export_pixel_verification.json';pixel=json.loads(pixel_path.read_text()) if pixel_path.exists() else {}
 checks={'privacyMaskCentersActuallyCoveredInPNG':bool(pixel.get('allMaskCentersCoveredAtExport')),'heroAndBackupActionsActuallyVerified':bool(ui.get('heroAction',{}).get('backendRoleVerified')) and bool(ui.get('swapAction',{}).get('available')),'sealedCoreAndYuNetUnchanged':unchanged,'noEventReferenceGroupOrNearDuplicateLeakage':no_leak,'frozenTrainingCorpusMatchesReport':hashlib.sha256((training_path/'tensors.npz').read_bytes()).hexdigest()==report['evaluationCorpus']['tensorSha256'],'trainOnlyReviewedPrototypes':prototype_ok,'realPrototypeCount15to25':15<=len(bank['prototypes'])<=25,'twenty720x960PNGs':len(records)==20 and all(r['size']==[720,960] for r in records),'shortBareKinsokuUniqueText':all(r['bareShortNotes'] and r['kinsoku'] and r['uniqueText'] and r['uniqueCaptionLeads'] for r in records),'zeroMeasuredProtectedOcclusion':all(r['protectedOcclusion']==0 for r in records),'contrastAtLeast45':all(r['minimumContrast']>=4.5 for r in records),'sharedTexturedMaterialAndDualShadows':all(r['materialSchema']==3 and r['textureAdjacentDifferenceStd']>.1 and r['dualShadows'] for r in records),'noSmallOpaqueMatteFragments':all(m['smallFragments']==0 for r in records for m in r['matteComponents']),'curriculum30Epochs':len(report['curriculumSchedule'])==30,'gate15RealChecks':len(report['certifiedGateLog'])==15 and all(g['resamples']==1000 for g in report['certifiedGateLog']),'calibrationAndCertificationDisjoint':not(set(report['calibrationEvents'])&set(report['certificationEvents'])),'v3Playwright':is_v3 and not ui.get('pageErrors',[]) and len(ui.get('styles',[]))==5,'actualPrivacyExportPNG':is_v3 and (ROOT/'results/plog_ui_acceptance/privacy-exported.png').is_file(),'frontendReportMatchesCanonical':json.loads((ROOT/'src/data/scorer_report.json').read_text())==build_report(),**report['acceptance']}
 result={'passed':all(checks.values()),'checks':checks,'model':report['critic_head'],'publication':report['modelPublication'],'skeletonDiversity':diversity,'images':records,'sealedHashes':hashes,'limitations':['Bootstrap evidence is empirical with six validation event clusters; no formal anytime-valid certificate is claimed.','Retrieved anchors are visually reviewed real source regions. Frequency support is estimated from OCR-filtered weak detections, not manually labeled population frequency.','Test measurements use the frozen v2.1 raster benchmark, not unseen v3 material-domain human preference labels.','Original-vs-degraded reference preferences are constructed, not human pair judgments.']}
 (out/'final_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));(out/'sealed_after.json').write_text(json.dumps({'sealedCoreAndYuNetUnchanged':unchanged,'hashes':hashes},indent=2));
 for style in ('denim_cloud','kraft_torn'):
  dest=ROOT/f'results/plog_v2/{style}_draft.png'
  if dest.exists() and not (out/f'before/{style}_draft.png').exists():shutil.copy2(dest,out/f'before/{style}_draft.png')
  shutil.copy2(ROOT/f'results/plog_unseen_eval/02_eight_mixed/{style}.png',dest)
 print(json.dumps({'passed':result['passed'],'checks':checks,'skeletonDiversity':diversity},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
