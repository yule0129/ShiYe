import {capBounds,capTexture,depthCapPlan,depthMode} from '../../shared/depthPop.mjs';

const boxOf=element=>{const {x,y,width:w,height:h}=element.getBoundingClientRect();return {x,y,w,h};};
const overlaps=(a,b)=>a.x<b.x+b.w&&b.x<a.x+a.w&&a.y<b.y+b.h&&b.y<a.y+a.h;
window.applyDepthPop=async ({mode:requested,mattes})=>{
 const mode=depthMode(requested);
 const rejected=reason=>({mode,enabled:false,reason,overlapPixels:0});
 if(mode==='off')return rejected('disabled');
 const frames=[...document.querySelectorAll('.photo')];
 const {rects,faces}=window.__photoGeometry;
 const blockers=[...document.querySelectorAll('.text-block,.note,.music,.rec,.page-counter')].map(boxOf);
 const sorted=rects.toSorted((a,b)=>b.w*b.h-a.w*a.h);
 for(const slot of sorted){
  const mask=mattes[slot.index];
  if(!mask)continue;
  const figure=frames.find(frame=>Number(frame.dataset.index)===slot.index);
  if(slot.clip.startsWith('path('))continue;
  const image=figure.querySelector('img'),style=getComputedStyle(image);
  const scale=Math.max(slot.w/image.naturalWidth,slot.h/image.naturalHeight);
  const sw=image.naturalWidth*scale,sh=image.naturalHeight*scale;
  const [px,py]=style.objectPosition.split(' ').map(parseFloat);
  const plan=depthCapPlan(mask,slot.w,slot.h,sw,sh,(sw-slot.w)*px/100,(sh-slot.h)*py/100);
  if(!plan||(mode==='auto'&&plan.rise<18))continue;
  const matrix=new DOMMatrix(slot.m).translate(slot.pad,slot.pad);
  const band=capBounds(matrix,slot.w,plan.edge+7,Math.max(slot.pad+3,6));
  if(band.x<0||band.y<0||band.x+band.w>900||band.y+band.h>1200||
    [...blockers,...faces,...frames.filter(frame=>frame!==figure).map(boxOf)].some(b=>overlaps(band,b)))continue;
  const source=new Image();source.src=mask.url;await source.decode();
  const alpha=document.createElement('canvas');alpha.width=source.naturalWidth;alpha.height=source.naturalHeight;
  const matte=alpha.getContext('2d',{willReadFrequently:true});
  matte.drawImage(source,0,0);
  const pixels=matte.getImageData(0,0,alpha.width,alpha.height);
  for(let i=0;i<pixels.data.length;i+=4)pixels.data[i+3]=pixels.data[i];
  matte.putImageData(pixels,0,0);
  const texture=capTexture(image,alpha,plan);
  const overlay=document.createElement('canvas');overlay.id='depth-pop';overlay.width=1800;overlay.height=2400;overlay.setAttribute('aria-hidden','true');
  const ctx=overlay.getContext('2d');
  ctx.scale(2,2);ctx.transform(matrix.a,matrix.b,matrix.c,matrix.d,matrix.e,matrix.f);
  ctx.fillStyle=getComputedStyle(figure).backgroundColor;
  if(ctx.fillStyle==='rgba(0, 0, 0, 0)')ctx.fillStyle='#faf7ef';
  ctx.fillRect(-slot.pad,plan.edge,slot.w+slot.pad*2,5);
  ctx.shadowColor='rgba(26,18,13,.22)';ctx.shadowBlur=4;ctx.shadowOffsetY=2;
  ctx.drawImage(texture,0,0,slot.w,texture.height/2);
  const visible=ctx.getImageData(0,0,1800,2400).data;
  let overlapPixels=0,foregroundPixels=0;
  for(let y=Math.max(0,Math.floor(band.y*2));y<Math.min(2400,Math.ceil((band.y+band.h)*2));y++){
   for(let x=Math.max(0,Math.floor(band.x*2));x<Math.min(1800,Math.ceil((band.x+band.w)*2));x++){
    if(!visible[(y*1800+x)*4+3])continue;
    foregroundPixels++;
    if(blockers.some(b=>x/2>=b.x&&x/2<b.x+b.w&&y/2>=b.y&&y/2<b.y+b.h))overlapPixels++;
   }
  }
  if(overlapPixels||foregroundPixels<slot.w*8)continue;
  const cut=slot.pad+plan.edge;
  figure.style.maskImage=`linear-gradient(to bottom,transparent ${cut}px,#000 ${cut}px)`;
  document.querySelector('#page').append(overlay);
  return {mode,enabled:true,sourceIndex:slot.index,model:'U2NetP',foregroundFraction:mask.fraction,protrusionPx:plan.rise,overlapPixels,foregroundPixels,bounds:band};
 }
 return rejected(mattes.some(Boolean)?'no_safe_top_edge':'foreground_quality');
};
