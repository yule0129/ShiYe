import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import {chromium} from 'playwright';

const base=process.env.SHIYE_TEST_URL??'http://127.0.0.1:8000';
const out='results/v6_visual_ai',shots=out+'/screenshots_v61';
const dataset='dataset/multiview_social_benchmark/events';
const group=(folder,numbers)=>numbers.map(n=>`${dataset}/${folder}/${folder.split('/')[1]}_${String(n).padStart(3,'0')}.jpg`);
const fixtures=[
 {name:'graduation',folder:'train/wiki_people_graduation_group',files:group('train/wiki_people_graduation_group',[6,3,9]),expected:['group','graduation']},
 {name:'pottery',folder:'train/wiki_sup_pottery',files:group('train/wiki_sup_pottery',[19,1,11]),expected:['pottery'],noFaces:true},
 {name:'coffee',folder:'train/wiki_sup_coffee',files:group('train/wiki_sup_coffee',[0,4,11]),expected:['coffee']},
];
const modelNames=['face_detection_yunet_2023mar.onnx','scene_tagger_mnv3.onnx','plog_v4_critic.onnx'];
function check(report,copy){
 for(const key of ['faceOcclusionRate','croppedFaceCount','journalPhotoOverlapCount','notePhotoOverlapCount','contrastPaperCount'])assert.equal(report[key],0,key);
 assert(report.minLowerDecileContrast>=7,'contrast');
 assert.equal(copy.roboticBlacklistHits,0);
 assert.equal(report.depthPop.overlapPixels,0);
}
function verifyLabels(expected,labels){
 assert(expected.some(id=>labels.some(item=>item.id===id)),JSON.stringify(labels));
}
const imageBytes=data=>Buffer.from(data.split(',',2)[1],'base64');
const dimensions=bytes=>[bytes.readUInt32BE(16),bytes.readUInt32BE(20)];
async function onlinePages(mode,files,themeKey='warm_paper'){
 const photos=await Promise.all(files.map(async (file,i)=>({id:'sample-'+i,preferred:i===0,imageBase64:'data:image/jpeg;base64,'+(await fs.readFile(file)).toString('base64')})));
 const response=await fetch(base+'/api/plog_v4',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({photos,themeKey,carrierMode:'bare',depthPopMode:mode})});
 const result=await response.json();
 assert(response.ok,JSON.stringify(result).slice(0,400));
 return result;
}
async function writeOnline(result,name){
 const url=base+result.selected.imageUrl;
 const response=await fetch(url);
 assert(response.ok,url);
 const bytes=Buffer.from(await response.arrayBuffer());
 assert.deepEqual(dimensions(bytes),[1800,2400]);
 await fs.writeFile(shots+'/'+name+'.png',bytes);
 return {report:result.selected.report,copy:result.copyGate};
}
const browser=await chromium.launch({channel:'chrome'});
const errors=[],runs=[],depthProbes=[];
try {
 await fs.mkdir(shots,{recursive:true});
 const context=await browser.newContext({viewport:{width:412,height:915},isMobile:true,hasTouch:true,deviceScaleFactor:2,acceptDownloads:true});
 const p=await context.newPage();
 const responses=[],posts=[];
 let disconnected=false;
 p.setDefaultTimeout(90000);
 p.on('pageerror',e=>errors.push(e.message));
 p.on('response',r=>{if(disconnected&&/\/models\/|\/ort\//.test(r.url()))responses.push({path:new URL(r.url()).pathname,fromServiceWorker:r.fromServiceWorker(),status:r.status()});});
 p.on('request',r=>{if(disconnected&&r.method()==='POST')posts.push(r.url());});
 await p.goto(base+'/?offline=1');
 await p.evaluate(()=>navigator.serviceWorker.ready.then(()=>true));
 await p.waitForFunction(()=>!!navigator.serviceWorker.controller);
 const cached=await p.evaluate(async names=>await Promise.all(names.map(async name=>({name,cached:!!await caches.match('/models/'+name)}))),modelNames);
 assert(cached.every(item=>item.cached));
 await context.setOffline(true);disconnected=true;
 let screenshotSaved=false;
 for(const fixture of fixtures){
  await p.reload({waitUntil:'domcontentloaded'});
  assert.equal(await p.evaluate(()=>navigator.onLine),false);
  assert.equal(await p.getByRole('textbox',{name:'离线一句话引导'}).inputValue(),'');
  await p.locator('[data-offline-files]').setInputFiles(fixture.files.map(file=>path.resolve(file)));
  await p.waitForFunction(()=>{
   const image=document.querySelector('[data-offline-preview]');
   return image?.naturalWidth===1800&&JSON.parse(image.dataset.offlineReport).modelForwardRan;
  });
  const preview=p.locator('[data-offline-preview]');
  const report=JSON.parse(await preview.getAttribute('data-offline-report'));
  const bytes=imageBytes(await preview.getAttribute('src'));
  assert.deepEqual(dimensions(bytes),[1800,2400]);
  await fs.writeFile(shots+'/zero-'+fixture.name+'.png',bytes);
  check(report,report.copy);
  verifyLabels(fixture.expected,report.sceneConcepts);
  if(fixture.noFaces){
   assert.equal(report.detectedFaces,0);
   assert(!/笑脸|看镜头|合影|合照|正脸/.test(JSON.stringify(report.copy)));
  }
  const uiWidth=await p.evaluate(()=>({scrollWidth:document.documentElement.scrollWidth,innerWidth}));
  assert.equal(uiWidth.scrollWidth,uiWidth.innerWidth);
  assert.equal(await p.locator('[aria-label="创作工具"] button').count(),4);
  const live=await onlinePages('auto',fixture.files);
  const online=await writeOnline(live,'local-'+fixture.name);
  check(online.report,online.copy);
  verifyLabels(fixture.expected,online.copy.evidence.sceneConcepts);
  if(fixture.noFaces)assert.equal(online.copy.evidence.totalFaces,0);
  runs.push({fixture:fixture.name,files:fixture.files,userIntentSupplied:false,online,offline:report,uiWidth});
  console.log(fixture.name,report.sceneConcepts.map(row=>row.id),online.copy.evidence.sceneConcepts.map(row=>row.id),report.depthPop,online.report.depthPop);
  if(!screenshotSaved){
   await p.getByRole('button',{name:'护栏详情',exact:true}).click();
   const details=p.getByRole('dialog',{name:'排版检验'});
   await details.getByText('SceneTagger',{exact:true}).waitFor();
   await p.waitForTimeout(650);
   await p.screenshot({path:shots+'/offline-three-models.png',fullPage:true,animations:'disabled'});
   await details.screenshot({path:shots+'/offline-three-models-panel.png',animations:'disabled'});
   screenshotSaved=true;
   await p.getByRole('button',{name:'关闭排版检验'}).click();
   const download=p.waitForEvent('download');
   await p.getByRole('button',{name:'导出高清',exact:true}).click();
   await (await download).saveAs(shots+'/offline-export.png');
  }
 }
 const coffee=fixtures[2].files,pottery=fixtures[1].files;
 const experiments=[pottery,coffee,[...pottery.slice(0,1),...coffee.slice(0,2)],[...coffee.slice(1),pottery[0]]];
 let enabled=false,depthComparison;
 for(const files of experiments){
  for(const theme of ['warm_paper','bw_editorial','dark_chalkboard','sunny_calendar','blur_cinema']){
   const state=await onlinePages('on',files,theme);
   const report=state.selected.report;
   check(report,state.copyGate);
   depthProbes.push({files,theme,depthPop:report.depthPop,faceOcclusionRate:report.faceOcclusionRate,
    croppedFaceCount:report.croppedFaceCount,journalPhotoOverlapCount:report.journalPhotoOverlapCount,
    minLowerDecileContrast:report.minLowerDecileContrast});
   if(report.depthPop.enabled){
    assert(report.depthPop.foregroundFraction>=.12&&report.depthPop.foregroundFraction<=.65);
    assert(report.depthPop.protrusionPx>=12&&report.depthPop.protrusionPx<=34);
    const off=await onlinePages('off',files,theme);
    assert.equal(off.selected.report.depthPop.enabled,false);
    assert.equal(off.selected.variationSignature,state.selected.variationSignature);
    assert.equal(off.copyGate.displayTitle,state.copyGate.displayTitle);
    assert.deepEqual(off.copyGate.lead,state.copyGate.lead);
    const before=await writeOnline(off,'depth-off'),after=await writeOnline(state,'depth-on');
    depthComparison={files,theme,variationSignature:state.selected.variationSignature,
      before:before.report,after:after.report};
    enabled=true;break;
   }
  }
  if(enabled)break;
 }
 await p.getByRole('button',{name:'微调',exact:true}).click();
 const sheet=p.getByRole('dialog',{name:'微调'});
 await sheet.getByRole('group',{name:'主体破框'}).getByRole('button',{name:'关闭',exact:true}).click();
 await p.waitForFunction(()=>JSON.parse(document.querySelector('[data-offline-preview]').dataset.offlineReport).depthPop.mode==='off');
 await sheet.getByRole('group',{name:'主体破框'}).getByRole('button',{name:'开启',exact:true}).click();
 await p.waitForFunction(()=>JSON.parse(document.querySelector('[data-offline-preview]').dataset.offlineReport).depthPop.mode==='on');
 const threeModels=modelNames.map(name=>{
  const matches=responses.filter(row=>row.path==='/models/'+name);
  assert(matches.length&&matches.every(row=>row.fromServiceWorker&&row.status===200),name);
  return {name,fromServiceWorker:true,requests:matches.length};
 });
 assert.deepEqual(posts,[]);
 assert.deepEqual(errors,[]);
 const result={zeroInput:runs,depthProbes,depthComparisonCaptured:enabled,depthComparison,
  coldOffline:{coldReload:true,navigatorOnline:false,modelForwardRan:true,threeModels,
   assetResponses:responses,cloudUploads:posts,exportDimensions:dimensions(await fs.readFile(shots+'/offline-export.png'))},
  pageErrors:errors};
 await fs.writeFile(out+'/visual_acceptance.json',JSON.stringify(result,null,2));
 assert(enabled,'No image passed the depth-pop qualifications in the fixture set');
}finally{await browser.close();}
