/** Same real rendered pages and same original model head in all runtimes. */
import {chromium} from 'playwright';import fs from 'node:fs/promises';import assert from 'node:assert/strict';
const report=JSON.parse(await fs.readFile('results/v6_ondevice/onnx_parity_report.json','utf8')),browser=await chromium.launch({channel:'chrome',headless:true}),context=await browser.newContext({viewport:{width:1440,height:900}}),page=await context.newPage(),errors=[],requests=[];page.setDefaultTimeout(120000);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>requests.push(r.url()));
try{
 await page.goto('http://127.0.0.1:8000/?device-check=1');await page.waitForFunction(()=>window.shiyeDeviceDiagnostics);await page.evaluate(()=>window.shiyeDeviceDiagnostics.loadDeviceModels());
 const rows=[];
 for(const sample of report.samples){
  const image=(await fs.readFile(sample.image)).toString('base64'),tensor=(await fs.readFile(sample.tensor)).toString('base64');
  const result=await page.evaluate(async({image,tensor})=>{
   const raw=Uint8Array.from(atob(tensor),c=>c.charCodeAt(0)),expected=new Float32Array(raw.buffer),img=new Image();img.src='data:image/png;base64,'+image;await img.decode();const api=window.shiyeDeviceDiagnostics,input=api.criticInput(img,img.naturalWidth,img.naturalHeight);let inputDiff=0;for(let i=0;i<input.length;i++)inputDiff=Math.max(inputDiff,Math.abs(input[i]-expected[i]));
   return {inputMaxAbsDiff:inputDiff,fromImage:await api.runCriticTensor(input),fromReference:await api.runCriticTensor(expected)};
  },{image,tensor});
  const difference=Math.abs(result.fromImage.raw-sample.torchRaw[0]);console.log(sample.id,result.inputMaxAbsDiff,difference,result.fromImage.score-sample.torchScore[0]);assert(difference<1e-4,JSON.stringify(result));assert(result.inputMaxAbsDiff<1e-6);
  rows.push({id:sample.id,...result,maxAbsDiff:difference,calibratedScoreAbsDiff:Math.abs(result.fromImage.score-sample.torchScore[0])});
 }
 assert.deepEqual(errors,[]);report.browserParity={passed:true,executionProvider:'wasm',samples:rows,maxAbsDiff:Math.max(...rows.map(r=>r.maxAbsDiff)),preprocessMaxAbsDiff:Math.max(...rows.map(r=>r.inputMaxAbsDiff)),calibratedScoreMaxAbsDiff:Math.max(...rows.map(r=>r.calibratedScoreAbsDiff)),pageErrors:errors,localRuntimeRequests:requests.filter(u=>/wasm|\.onnx|\/ort\//.test(u))};await fs.writeFile('results/v6_ondevice/onnx_parity_report.json',JSON.stringify(report,null,2));
}catch(error){console.error(error);throw error;}finally{await browser.close();}
