/** Conservative visible-alpha admission in the 900 × 1200 page coordinate space. */
export function depthMode(value) {
 return ['auto','on','off'].includes(value)?value:'auto';
}
export function depthMatte(probability,width,height) {
 let candidates=0;
 for(const value of probability)if(value>=.52)candidates++;
 const fraction=candidates/(width*height);
 if(fraction<.12||fraction>.65)return null;
 // Keep one dominant connected silhouette. Loose islands produce edge debris.
 const seen=new Uint8Array(probability.length), queue=new Int32Array(probability.length);
 let main=[];
 for(let i=0;i<probability.length;i++){
  if(seen[i]||probability[i]<.52)continue;
  let head=0, tail=1;queue[0]=i;seen[i]=1;
  while(head<tail){
   const point=queue[head++], x=point%width, y=Math.floor(point/width);
   for(const next of [x>0?point-1:-1,x<width-1?point+1:-1,y>0?point-width:-1,y<height-1?point+width:-1]){
    if(next>=0&&!seen[next]&&probability[next]>=.52){seen[next]=1;queue[tail++]=next;}
   }
  }
  if(tail>main.length)main=queue.slice(0,tail);
 }
 if(main.length/candidates<.82||main.length/probability.length<.12)return null;
 const alpha=new Uint8ClampedArray(probability.length);
 let top=height,topContact=0,x0=width,x1=0,bottom=0;
 for(const index of main){
  const y=Math.floor(index/width),x=index%width;
  top=Math.min(top,y);bottom=Math.max(bottom,y);x0=Math.min(x0,x);x1=Math.max(x1,x);
  if(y<3)topContact++;
  const p=Math.max(0,Math.min(1,(probability[index]-.42)/.4));
  alpha[index]=Math.round(255*p*p*(3-2*p));
 }
 const solidity=main.length/((bottom-top+1)*(x1-x0+1));
 if(topContact>width*.05||bottom-top<height*.24||solidity<.40)return null;
 return {alpha,fraction:main.length/probability.length,top:top/height,solidity};
}
export function depthCapPlan(mask,destWidth,destHeight,scaleWidth,scaleHeight,offsetX=0,offsetY=0) {
 const smoothTop=mask.top*scaleHeight-offsetY;
 const rise=Math.round(Math.min(34,Math.max(12,destHeight*.075)));
 const edge=Math.round(smoothTop+rise);
 if(smoothTop<1||smoothTop>destHeight*.22||edge>destHeight*.32)return null;
 return {edge, rise, top:smoothTop,destWidth,destHeight,scaleWidth,scaleHeight,offsetX,offsetY};
}
export function capBounds(matrix,width,edge,margin=5) {
 const points=[[-margin,-margin],[width+margin,-margin],[width+margin,edge+margin],[-margin,edge+margin]]
  .map(([x,y])=>new DOMPoint(x,y).matrixTransform(matrix));
 const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
 return {x:Math.min(...xs),y:Math.min(...ys),w:Math.max(...xs)-Math.min(...xs),h:Math.max(...ys)-Math.min(...ys)};
}
export function capTexture(image,alpha,plan) {
 const canvas=document.createElement('canvas');
 canvas.width=Math.round(plan.destWidth*2);canvas.height=Math.ceil((plan.edge+7)*2);
 const ctx=canvas.getContext('2d');ctx.scale(2,2);
 ctx.drawImage(image,-plan.offsetX,-plan.offsetY,plan.scaleWidth,plan.scaleHeight);
 ctx.globalCompositeOperation='destination-in';
 ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality='high';
 ctx.drawImage(alpha,-plan.offsetX,-plan.offsetY,plan.scaleWidth,plan.scaleHeight);
 ctx.globalCompositeOperation='source-over';
 return canvas;
}
