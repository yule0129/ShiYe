/** Local WASM sessions only. No user pixels are transmitted to an API. */
import * as ort from 'onnxruntime-web/wasm';
import {criticInput} from './criticPreprocess';
import catalog from '../../shared/sceneConcepts.mjs';
import {topScenePredictions,sceneObservations} from '../../shared/sceneEvidence.mjs';
export {criticInput} from './criticPreprocess';
ort.env.wasm.wasmPaths='/ort/';ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
let config:{center:number;denominator:number};
let sessions:Promise<{yunet:ort.InferenceSession;critic:ort.InferenceSession;scene:ort.InferenceSession}>|undefined;
export function loadDeviceModels(){
 return sessions??=(async()=>{config=await (await fetch('/models/critic_config.json')).json();const options:ort.InferenceSession.SessionOptions={executionProviders:['wasm'],graphOptimizationLevel:'disabled'};const [yunet,critic,scene]=await Promise.all([ort.InferenceSession.create('/models/face_detection_yunet_2023mar.onnx',options),ort.InferenceSession.create('/models/plog_v4_critic.onnx',options),ort.InferenceSession.create('/models/scene_tagger_mnv3.onnx',options)]);return {yunet,critic,scene};})().catch(error=>{sessions=undefined;throw error;});
}
export interface DeviceFace{x:number;y:number;w:number;h:number;score:number;landmarks:{x:number;y:number}[]}
export async function runCriticTensor(input:Float32Array){
 const {critic}=await loadDeviceModels(),start=performance.now();const result=await critic.run({image:new ort.Tensor('float32',input,[1,3,256,192])});
 const raw=Number(result.raw.data[0]);for(const tensor of Object.values(result))tensor.dispose();return {raw,score:100/(1+Math.exp(-(raw-config.center)/config.denominator)),ms:performance.now()-start};
}
export async function scoreCanvas(canvas:HTMLCanvasElement){const started=performance.now(),input=criticInput(canvas,canvas.width,canvas.height),preprocessMs=performance.now()-started;return {...await runCriticTensor(input),preprocessMs};}
const iou=(a:DeviceFace,b:DeviceFace)=>{const intersect=Math.max(0,Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x))*Math.max(0,Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y));return intersect/(a.w*a.h+b.w*b.h-intersect);};
export async function detectDeviceFaces(image:HTMLImageElement){
 const {yunet}=await loadDeviceModels(),start=performance.now(),scale=Math.min(1,640/Math.max(image.naturalWidth,image.naturalHeight));
 const width=Math.round(image.naturalWidth*scale),height=Math.round(image.naturalHeight*scale),canvas=document.createElement('canvas');canvas.width=640;canvas.height=640;
 const context=canvas.getContext('2d',{willReadFrequently:true})!;context.fillStyle='#000';context.fillRect(0,0,640,640);context.drawImage(image,0,0,width,height);const pixels=context.getImageData(0,0,640,640).data,input=new Float32Array(3*640*640);
 for(let i=0;i<640*640;i++){input[i]=pixels[i*4+2];input[640*640+i]=pixels[i*4+1];input[2*640*640+i]=pixels[i*4];}
 const output=await yunet.run({input:new ort.Tensor('float32',input,[1,3,640,640])}),proposals:DeviceFace[]=[];
 for(const stride of [8,16,32]){
  const cls=output['cls_'+stride].data as Float32Array,obj=output['obj_'+stride].data as Float32Array,boxes=output['bbox_'+stride].data as Float32Array,kps=output['kps_'+stride].data as Float32Array,columns=640/stride;
  for(let index=0;index<cls.length;index++){
   const score=Math.sqrt(Math.max(0,Math.min(1,cls[index]))*Math.max(0,Math.min(1,obj[index])));if(score<.58)continue;
   const col=index%columns,row=Math.floor(index/columns),cx=(col+boxes[index*4])*stride,cy=(row+boxes[index*4+1])*stride,w=Math.exp(boxes[index*4+2])*stride,h=Math.exp(boxes[index*4+3])*stride;
   if(cx<0||cy<0||cx>=width||cy>=height)continue;
   const x=Math.max(0,(cx-w/2)/width),y=Math.max(0,(cy-h/2)/height),right=Math.min(1,(cx+w/2)/width),bottom=Math.min(1,(cy+h/2)/height);if(right<=x||bottom<=y)continue;
   proposals.push({x,y,w:right-x,h:bottom-y,score,landmarks:Array.from({length:5},(_,i)=>({x:(col+kps[index*10+i*2])*stride/width,y:(row+kps[index*10+i*2+1])*stride/height}))});
  }
 }
 const kept:DeviceFace[]=[];for(const face of proposals.sort((a,b)=>b.score-a.score).slice(0,5000))if(kept.every(other=>iou(face,other)<=.3))kept.push(face);
 const faces=kept.map(face=>{const x=Math.max(0,face.x-face.w*.15),y=Math.max(0,face.y-face.h*.20),right=Math.min(1,face.x+face.w*1.15),bottom=Math.min(1,face.y+face.h*1.12);return {...face,x,y,w:right-x,h:bottom-y};});
 for(const tensor of Object.values(output))tensor.dispose();
 return {faces,ms:performance.now()-start,inputSize:[640,640],sourceSize:[image.naturalWidth,image.naturalHeight],scoreThreshold:.58,nmsThreshold:.3};
}
const MEAN=[.485,.456,.406], STD=[.229,.224,.225];
export async function runSceneTensor(input:Float32Array){
 const {scene}=await loadDeviceModels(),start=performance.now();
 const tensor=new ort.Tensor('float32',input,[1,3,224,224]);
 const {logits}=await scene.run({image:tensor});
 const result={logits:Float32Array.from(logits.data as Float32Array),ms:performance.now()-start};
 logits.dispose();tensor.dispose();
 return result;
}
let sceneLabels:Promise<string[]>|undefined;
export async function tagDevicePhoto(image:HTMLImageElement,faces:number){
 const canvas=document.createElement('canvas');canvas.width=224;canvas.height=224;
 const ctx=canvas.getContext('2d',{willReadFrequently:true})!;
 const scale=256/Math.min(image.naturalWidth,image.naturalHeight);
 const width=Math.round(image.naturalWidth*scale),height=Math.round(image.naturalHeight*scale);
 ctx.drawImage(image,-Math.floor((width-224)/2),-Math.floor((height-224)/2),width,height);
 const pixels=ctx.getImageData(0,0,224,224).data,input=new Float32Array(3*224*224);
 let green=0,blue=0,brightness=0;
 for(let i=0;i<224*224;i++){
  const r=pixels[i*4],g=pixels[i*4+1],b=pixels[i*4+2];
  for(let c=0;c<3;c++)input[c*224*224+i]=(pixels[i*4+c]/255-MEAN[c])/STD[c];
  if(g>r+12&&g>b+12)green++;
  if(i<224*90&&b>r+22&&b>g+5)blue++;
  brightness+=Math.max(r,g,b)/255;
 }
 sceneLabels??=fetch('/models/scene_tagger_labels.json').then(response=>{
  if(!response.ok)throw Error('端侧视觉标签尚未缓存');
  return response.json();
 }).catch(error=>{sceneLabels=undefined;throw error;});
 const [run,labels]=await Promise.all([runSceneTensor(input),sceneLabels]);
 const top=topScenePredictions(run.logits,labels);
 return {top,ms:run.ms,observations:sceneObservations(top,faces,{upperBlue:blue/(224*90),green:green/(224*224),brightness:brightness/(224*224)},catalog)};
}

let depthSession:Promise<ort.InferenceSession>|undefined;
export async function segmentDevicePhoto(image:HTMLImageElement){
 const canvas=document.createElement('canvas');canvas.width=canvas.height=320;
 const ctx=canvas.getContext('2d',{willReadFrequently:true})!;
 ctx.drawImage(image,0,0,320,320);
 const pixels=ctx.getImageData(0,0,320,320).data,input=new Float32Array(3*320*320);
 let max=1;
 for(let i=0;i<pixels.length;i+=4)max=Math.max(max,pixels[i],pixels[i+1],pixels[i+2]);
 for(let i=0;i<320*320;i++)for(let c=0;c<3;c++)input[c*320*320+i]=(pixels[i*4+c]/max-MEAN[c])/STD[c];
 depthSession??=ort.InferenceSession.create('/models/depth_u2netp.onnx',{executionProviders:['wasm']})
  .catch(error=>{depthSession=undefined;throw error;});
 const model=await depthSession;
 const tensor=new ort.Tensor('float32',input,[1,3,320,320]);
 const outputs=await model.run({[model.inputNames[0]]:tensor},[model.outputNames[0]]);
 const output=outputs[model.outputNames[0]],probability=Float32Array.from(output.data as Float32Array);
 output.dispose();tensor.dispose();
 return probability;
}
if(new URLSearchParams(location.search).has('device-check'))Object.assign(window,{shiyeDeviceDiagnostics:{criticInput,runCriticTensor,detectDeviceFaces,loadDeviceModels,runSceneTensor,tagDevicePhoto}});
