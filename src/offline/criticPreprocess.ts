/** Pillow-compatible RGB Lanczos (22-bit coefficients, two uint8 passes). */
const PRECISION=4194304;
function coefficients(input:number,output:number){
 const scale=input/output,filterScale=Math.max(1,scale),support=3*filterScale;
 const sinc=(x:number)=>x===0?1:Math.sin(Math.PI*x)/(Math.PI*x);
 return Array.from({length:output},(_,index)=>{
  const center=(index+.5)*scale,start=Math.max(0,Math.trunc(center-support+.5)),end=Math.min(input,Math.trunc(center+support+.5));
  const raw=Array.from({length:end-start},(_,i)=>{const x=(i+start-center+.5)/filterScale;return x>=-3&&x<3?sinc(x)*sinc(x/3):0;});
  const total=raw.reduce((a,b)=>a+b,0);return {start,weights:raw.map(v=>Math.trunc(v/total*PRECISION+(v<0?-.5:.5)))};
 });
}
const clip=(sum:number)=>Math.max(0,Math.min(255,Math.floor(sum/PRECISION)));
export function criticInput(source:CanvasImageSource,width:number,height:number){
 const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;const context=canvas.getContext('2d',{willReadFrequently:true})!;context.drawImage(source,0,0,width,height);
 const rgb=context.getImageData(0,0,width,height).data,xc=coefficients(width,192),yc=coefficients(height,256),horizontal=new Uint8Array(192*height*3),resized=new Uint8Array(192*256*3);
 for(let y=0;y<height;y++)for(let x=0;x<192;x++)for(let ch=0;ch<3;ch++){
  const {start,weights}=xc[x];let sum=PRECISION/2;for(let k=0;k<weights.length;k++)sum+=rgb[(y*width+start+k)*4+ch]*weights[k];horizontal[(y*192+x)*3+ch]=clip(sum);
 }
 for(let y=0;y<256;y++)for(let x=0;x<192;x++)for(let ch=0;ch<3;ch++){
  const {start,weights}=yc[y];let sum=PRECISION/2;for(let k=0;k<weights.length;k++)sum+=horizontal[((start+k)*192+x)*3+ch]*weights[k];resized[(y*192+x)*3+ch]=clip(sum);
 }
 const tensor=new Float32Array(3*192*256),mean=[.485,.456,.406].map(Math.fround),std=[.229,.224,.225].map(Math.fround);
 for(let i=0;i<192*256;i++)for(let ch=0;ch<3;ch++)tensor[ch*192*256+i]=Math.fround(Math.fround(Math.fround(resized[i*3+ch]/255)-mean[ch])/std[ch]);
 return tensor;
}
