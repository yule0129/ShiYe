import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const proof=JSON.parse(await fs.readFile('results/plog_v4/final_copy_gate_selfcheck.json','utf8'));
const browser=await chromium.launch({channel:'chrome',headless:true});const page=await browser.newPage({viewport:{width:1440,height:1500}});page.setDefaultTimeout(240000);const errors=[],responses=[];page.on('pageerror',e=>errors.push(e.message));page.on('response',async r=>{if(r.url().endsWith('/api/generate_plog_candidates'))responses.push(await r.json());});
try{
 await page.goto('http://127.0.0.1:8000');
 await page.getByLabel('添加本地照片',{exact:true}).setInputFiles(proof.portraitFiles);
 await page.getByRole('button',{name:'还原现场',exact:true}).click();await page.getByRole('button',{name:'编进手账',exact:true}).click();
 await page.locator('[data-v4-preview]').waitFor();await page.waitForFunction(()=>{const image=document.querySelector('[data-v4-preview]');return image?.complete&&image.naturalWidth===1800});
 const result=responses.find(r=>r.selected);assert(result.copyGate.evidence.totalFaces>=2);assert(result.copyGate.portraitLanguageAllowed);assert.equal(result.selected.faceOcclusionRate,0);assert.equal(errors.length,0);
 await page.screenshot({path:'results/plog_v4/ui_v4_portrait_check.png',fullPage:true});
 await fs.writeFile('results/plog_v4/final_portrait_ui_check.json',JSON.stringify({pageErrors:errors,copyGate:result.copyGate,selected:result.selected},null,2));
 console.log(JSON.stringify({positiveTotalFaces:result.copyGate.evidence.totalFaces,portraitCopyAllowed:true,faceOcclusionRate:result.selected.faceOcclusionRate,pageErrors:errors}));
}finally{await browser.close();}
