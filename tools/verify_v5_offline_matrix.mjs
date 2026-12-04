import {chromium} from 'playwright';import fs from 'node:fs/promises';import path from 'node:path';import assert from 'node:assert/strict';
const root=process.cwd(),base=process.env.SHIYE_TEST_URL??'http://127.0.0.1:8032',browser=await chromium.launch({channel:'chrome',headless:true}),rows=[],errors=[];
try{
 const context=await browser.newContext({viewport:{width:412,height:915}});const page=await context.newPage();page.setDefaultTimeout(45000);page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base+'/?offline=1');await page.evaluate(()=>navigator.serviceWorker.ready);await page.waitForFunction(()=>navigator.serviceWorker.controller!==null);await context.setOffline(true);
 const names=['market_stall','half_finished','friends_group','rain_cafe','oct_sunset','market_wide_alt'];
 const themes={warm_paper:'暖纸拼贴',dark_chalkboard:'墨绿黑板',bw_editorial:'黑白杂志',blur_cinema:'模糊电影',sunny_calendar:'晴日日历',sky_bleed:'天空留白'};
 for(let n=2;n<=6;n++){
  await page.locator('[data-offline-files]').setInputFiles(names.slice(0,n).map(x=>path.join(root,'public/photos',x+'.jpg')));
  for(const [theme,label] of Object.entries(themes)){
   await page.getByRole('group',{name:'离线手账风格'}).getByRole('button',{name:label,exact:true}).click();
   for(const [mode,caption] of Object.entries({bare:'纯手写',sticky_note:'便签',receipt:'票根'})){
    await page.getByRole('group',{name:'离线文字载体'}).getByRole('button',{name:caption,exact:true}).click();
    console.log('checking',n,theme,mode);
    try{await page.waitForFunction(([count,t,m])=>{const preview=document.querySelector('[data-offline-preview]');if(!preview)return false;const r=JSON.parse(preview.getAttribute('data-offline-report'));return r.photoCount===count&&r.theme===t&&r.carrierMode===m&&preview.complete;},[n,theme,mode]);}catch(error){await page.screenshot({path:'results/v5_overnight/m4_matrix_failure.png',fullPage:true});console.log('DOM',await page.locator('body').innerText());throw error;}
    const r=JSON.parse(await page.locator('[data-offline-preview]').getAttribute('data-offline-report'));assert.equal(r.journalPhotoOverlapCount,0);assert(r.minLowerDecileContrast>=4.5);rows.push(r);
   }
  }
 }
 const duplicate=path.join(root,'public/photos/market_stall.jpg'),other=path.join(root,'public/photos/friends_group.jpg');
 await page.locator('[data-offline-files]').setInputFiles([duplicate,duplicate,other]);
 await page.waitForFunction(()=>{const image=document.querySelector('[data-offline-preview]');return image&&JSON.parse(image.getAttribute('data-offline-report')).deduplication?.removed===1;});
 await page.locator('[data-offline-files]').setInputFiles([duplicate,duplicate]);await page.getByRole('alert').filter({hasText:'去重后不足'}).waitFor();
 assert.equal(rows.length,90);assert.deepEqual(errors,[]);await fs.writeFile('results/v5_overnight/m4_offline_matrix.json',JSON.stringify({cases:90,allPassed:true,exactDuplicatesMerged:true,singleUniquePhotoRejected:true,pageErrors:errors,navigatorOnline:await page.evaluate(()=>navigator.onLine),reports:rows},null,2));console.log('All 90 offline count × theme × carrier combinations passed.');
}finally{await browser.close();}
