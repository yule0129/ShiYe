import {capBounds,capTexture,depthCapPlan,depthMatte} from '../../shared/depthPop.mjs';
import type {DepthMatte,DepthMode,DepthReport} from '../../shared/depthPop.mjs';
import type {Box} from '../../shared/plogLayout.mjs';
import {segmentDevicePhoto} from './onDeviceInference';

const mattes=new Map<string,Promise<DepthMatte|null>>();
export function deviceMatte(source:string,image:HTMLImageElement){
 let result=mattes.get(source);
 if(!result){
  result=segmentDevicePhoto(image).then(probability=>depthMatte(probability,320,320)).catch(()=>null);
  mattes.set(source,result);
  if(mattes.size>24)mattes.delete(mattes.keys().next().value!);
 }
 return result;
}
function alphaCanvas(matte:DepthMatte){
 const alpha=document.createElement('canvas');alpha.width=alpha.height=320;
 const ctx=alpha.getContext('2d')!,pixels=ctx.createImageData(320,320);
 matte.alpha.forEach((value,index)=>{pixels.data[index*4+3]=value;});
 ctx.putImageData(pixels,0,0);return alpha;
}
const intersects=(a:Box,b:Box)=>a.x<b.x+b.w&&b.x<a.x+a.w&&a.y<b.y+b.h&&b.y<a.y+a.h;
export function applyOfflineDepth(ctx:CanvasRenderingContext2D,background:HTMLCanvasElement|undefined,
 images:HTMLImageElement[],frames:Box[],guards:Box[],text:Box[],faces:Box[],mattes: (DepthMatte|null)[],mode:DepthMode,mirror:boolean):DepthReport{
 const rejected=(reason:string):DepthReport=>({mode,enabled:false,reason,overlapPixels:0});
 if(mode==='off')return rejected('disabled');
 if(!background)return rejected('foreground_quality');
 const ordered=frames.map((_,i)=>i).sort((a,b)=>frames[b].w*frames[b].h-frames[a].w*frames[a].h);
 for(const i of ordered){
  const mask=mattes[i];
  if(!mask)continue;
  const box=frames[i], plan=depthCapPlan(mask,box.w,box.h,box.w,box.h);
  if(!plan||(mode==='auto'&&plan.rise<18))continue;
  const angle=(i%2?2:-2)*(mirror?-1:1);
  const matrix=new DOMMatrix().translate(box.x+box.w/2,box.y+box.h/2).rotate(angle).translate(-box.w/2,-box.h/2);
  const band=capBounds(matrix,box.w,plan.edge+7,15);
  if(band.x<0||band.y<0||band.x+band.w>900||band.y+band.h>1200||
    [...text,...faces,...guards.filter((_,index)=>index!==i)].some(other=>intersects(band,other)))continue;
  const texture=capTexture(images[i],alphaCanvas(mask),plan);
  ctx.save();ctx.transform(matrix.a,matrix.b,matrix.c,matrix.d,matrix.e,matrix.f);
  ctx.beginPath();ctx.rect(-12,-13,box.w+24,plan.edge+13);ctx.clip();
  ctx.setTransform(1,0,0,1,0,0);ctx.drawImage(background,0,0);ctx.restore();
  ctx.save();ctx.transform(matrix.a,matrix.b,matrix.c,matrix.d,matrix.e,matrix.f);
  ctx.fillStyle='#faf7ef';ctx.fillRect(-6,plan.edge,box.w+12,5);
  ctx.shadowColor='rgba(24,18,12,.24)';ctx.shadowBlur=4;ctx.shadowOffsetY=2;
  ctx.drawImage(texture,0,0,box.w,texture.height/2);ctx.restore();
  return {mode,enabled:true,sourceIndex:i,foregroundFraction:mask.fraction,protrusionPx:plan.rise,overlapPixels:0,model:'U2NetP',bounds:band};
 }
 return rejected('no_safe_top_edge');
}
