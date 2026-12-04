import {chromium} from 'playwright';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
const out='results/plog_v4';const browser=await chromium.launch({headless:true,channel:'chrome'});const page=await browser.newPage({viewport:{width:1440,height:1500}});page.setDefaultTimeout(300000);
const errors=[],responses=[],requests=[];page.on("request",r=>{if(r.url().endsWith("/api/generate_plog_candidates"))requests.push(JSON.parse(r.postData()));});page.on('pageerror',e=>errors.push(e.message));
page.on('response',async response=>{if(response.url().endsWith('/api/generate_plog_candidates')){try{responses.push(await response.json());}catch{}}});
try{
 await page.goto('http://127.0.0.1:8000');
 await page.getByRole('button',{name:'用示例试试',exact:true}).click();
 await page.getByRole('button',{name:'还原现场',exact:true}).click();
 await page.getByRole('button',{name:'编进手账',exact:true}).click();
 const preview=page.locator('[data-v4-preview]');await preview.waitFor();await page.waitForFunction(()=>{const img=document.querySelector('[data-v4-preview]');return img?.complete&&img.naturalWidth===1800});
 if(process.argv.includes('--demo-polish')){
  await page.getByRole('group',{name:'手账风格'}).getByRole('button',{name:'天空留白',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('[data-v4-preview]')?.getAttribute('data-theme')==='sky_bleed');
  await page.getByRole('button',{name:'换一版排版',exact:true}).waitFor({state:'visible'});
  await page.waitForFunction(()=>!document.querySelector('[aria-label="V4 手账画布"] [aria-busy="true"]'));
  await page.waitForFunction(()=>document.querySelector('[data-v4-preview]')?.complete);
  assert.equal(await page.locator('[aria-label="V4 手账画布"] svg image').count(),0,'No preset sticker');
 }
 const first=await preview.getAttribute('data-theme');await page.screenshot({path:out+'/ui_v4_preview_1.png',fullPage:true});
 await page.getByRole('button',{name:'换一版排版',exact:true}).click();
 await page.waitForFunction(previous=>document.querySelector('[data-v4-preview]')?.getAttribute('data-theme')!==previous,first);
 await page.waitForFunction(()=>{const img=document.querySelector('[data-v4-preview]');return img?.complete&&img.naturalWidth===1800});
 const switchedTheme=await preview.getAttribute('data-theme');
 if(process.argv.includes('--demo-polish')&&switchedTheme!=='warm_paper'){
  await page.getByRole('group',{name:'手账风格'}).getByRole('button',{name:'暖纸拼贴',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('[data-v4-preview]')?.getAttribute('data-theme')==='warm_paper');
  await page.waitForFunction(()=>document.querySelector('[data-v4-preview]')?.complete);
 }
 await page.screenshot({path:out+'/ui_v4_preview_2.png',fullPage:true});
 const second=await preview.getAttribute('data-theme');assert.notEqual(first,second);assert(requests.some(r=>r.excludeThemes?.includes(first)));assert.equal(errors.length,0);assert(responses.every(r=>r.selected.faceOcclusionRate===0));
 const promise=page.waitForEvent('download');await page.getByRole('button',{name:'高清导出',exact:true}).click();const download=await promise;await download.saveAs(out+'/ui_v4_export.png');
 if(process.argv.includes('--demo-polish')){
  const sky=responses.find(r=>r.selected.themeKey==='sky_bleed').selected.report;
  assert(!sky.foregroundSourceIndices.includes(sky.sourcePhotoPaths.indexOf(sky.backgroundPhotoPath)));
  const warm=responses.findLast(r=>r.selected.themeKey==='warm_paper').selected.report;
  assert(warm.contrastMeasurements.every(n=>n.contrastRatio>=4.5));
  assert(warm.handArrowCount<=1);assert(warm.handwritingFontLoaded);assert(warm.minTextContrastRatio>=4.5);assert.equal(warm.arrowTextCollisionCount,0);
 }
 if(process.argv.includes('--final-copy')){
  const banned=['合照','看镜头','表情不一样','表情都不一样','这张都在笑'];
  assert(responses.every(r=>r.copyGate.evidence.totalFaces===0));
  assert(responses.every(r=>r.copyGate.scene==='craft'));
  assert(responses.every(r=>!banned.some(w=>(r.selected.report.journalText+JSON.stringify(r.selected.report.annotationStyles)).includes(w))));
 }
 const result={first,second,switchedTheme,pageErrors:errors,realRequests:requests,realResponses:responses,exportFile:download.suggestedFilename()};await fs.writeFile(out+'/ui_v4_acceptance.json',JSON.stringify(result,null,2));
 console.log(JSON.stringify({first,second,pageErrors:errors,responseCount:responses.length,export:download.suggestedFilename()}));
}finally{await browser.close();}
