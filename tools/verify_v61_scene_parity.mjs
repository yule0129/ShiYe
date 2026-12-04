import {chromium} from 'playwright';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';

const out='results/v6_visual_ai';
const base=process.env.SHIYE_TEST_URL??'http://127.0.0.1:8000';
const reference=JSON.parse(await fs.readFile(out+'/scene_python_parity.json','utf8'));
const browser=await chromium.launch({channel:'chrome'});
try{
 const page=await browser.newPage();
 const errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.goto(base+'/?offline=1&device-check');
 await page.waitForFunction(()=>window.shiyeDeviceDiagnostics);
 await page.evaluate(()=>window.shiyeDeviceDiagnostics.loadDeviceModels().then(()=>true));
 const rows=[];
 for(const sample of reference.samples){
  const input=await fs.readFile(sample.tensor);
  const actual=await page.evaluate(async encoded=>{
   const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
   const measured=await window.shiyeDeviceDiagnostics.runSceneTensor(new Float32Array(bytes.buffer));
   return {logits:Array.from(measured.logits),ms:measured.ms};
  },input.toString('base64'));
  const compare=expected=>Math.max(...expected.map((value,i)=>Math.abs(value-actual.logits[i])));
  rows.push({photo:sample.photo,ms:actual.ms,torchVsBrowser:compare(sample.torch),onnxVsBrowser:compare(sample.onnx)});
 }
 const maxAbsDiff=Math.max(reference.torchVsOnnxMaxAbsDiff,...rows.flatMap(r=>[r.torchVsBrowser,r.onnxVsBrowser]));
 assert(maxAbsDiff<1e-4,maxAbsDiff);
 assert.deepEqual(errors,[]);
 const result={bytes:reference.bytes,sizeMB:reference.bytes/1e6,sizeMiB:reference.bytes/1048576,
  maxAbsDiff,torchVsOnnxMaxAbsDiff:reference.torchVsOnnxMaxAbsDiff,torchVsBrowserMaxAbsDiff:Math.max(...rows.map(r=>r.torchVsBrowser)),
  onnxVsBrowserMaxAbsDiff:Math.max(...rows.map(r=>r.onnxVsBrowser)),
  browserMeanSingleImageMs:rows.reduce((sum,r)=>sum+r.ms,0)/rows.length,samples:rows,
  scope:'Shared preprocessed tensors; raw class logits; warm browser forward only'};
 await fs.writeFile(out+'/scene_tagger_parity.json',JSON.stringify(result,null,2));
 console.log(maxAbsDiff,result.browserMeanSingleImageMs);
}finally{await browser.close();}
