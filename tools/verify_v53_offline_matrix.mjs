/** Actual disconnected browser matrix: all safety values are produced by canvas. */
import {chromium} from 'playwright';import fs from 'node:fs/promises';import path from 'node:path';import assert from 'node:assert/strict';
const b=await chromium.launch({channel:'chrome',headless:true}),c=await b.newContext({viewport:{width:412,height:915}}),p=await c.newPage(),rows=[],errors=[];p.setDefaultTimeout(40000);p.on('pageerror',e=>errors.push(e.message));
const themes={warm_paper:'暖纸拼贴',dark_chalkboard:'墨绿黑板',bw_editorial:'黑白杂志',blur_cinema:'模糊电影',sunny_calendar:'晴日日历',sky_bleed:'天空留白'};
try{
 await p.goto('http://127.0.0.1:8032/?offline=1');await p.evaluate(()=>navigator.serviceWorker.ready);await p.waitForFunction(()=>navigator.serviceWorker.controller);await c.setOffline(true);
 for(let n=2;n<=6;n++){
  await p.reload();await p.locator('[data-offline-files]').setInputFiles(['market_stall','half_finished','friends_group','rain_cafe','oct_sunset','market_wide_alt'].slice(0,n).map(x=>path.resolve('public/photos/'+x+'.jpg')));await p.locator('[data-offline-preview]').waitFor();await p.getByRole('button',{name:'微调',exact:true}).click();const sheet=p.getByRole('dialog',{name:'微调'});
  for(const [theme,label] of Object.entries(themes)){
   await sheet.getByRole('group',{name:'离线手账风格'}).getByRole('button',{name:label,exact:true}).click();
   for(const [mode,label] of Object.entries({bare:'纯手写',sticky_note:'便签',receipt:'票根'})){
    await sheet.getByRole('group',{name:'离线文字载体'}).getByRole('button',{name:label,exact:true}).click();
    await p.waitForFunction(([t,m,n])=>{const im=document.querySelector('[data-offline-preview]');if(!im)return false;const r=JSON.parse(im.dataset.offlineReport);return r.theme===t&&r.carrierMode===m&&r.photoCount===n&&im.complete;},[theme,mode,n]);
    const row=JSON.parse(await p.locator('[data-offline-preview]').getAttribute('data-offline-report'));rows.push(row);console.log(n,theme,mode,row.minPhotoEdgePx,row.minLowerDecileContrast);assert.equal(row.journalPhotoOverlapCount,0);assert(row.minLowerDecileContrast>=7);
   }
  }
 }
 assert.equal(rows.length,90);assert.deepEqual(errors,[]);await fs.writeFile('results/v5_overnight/v53/offline_matrix.json',JSON.stringify({cases:90,allPassed:true,navigatorOnline:await p.evaluate(()=>navigator.onLine),pageErrors:errors,reports:rows},null,2));
}catch(e){await p.screenshot({path:'results/v5_overnight/v53/offline_failure.png',fullPage:true});console.error(await p.locator('body').innerText());throw e;}finally{await b.close();}
