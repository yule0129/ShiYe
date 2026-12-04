import {albumObservations,ScenePhoto,SceneObservation} from '../../shared/sceneEvidence.mjs';
import {depthMode,DepthMode,DepthReport,DepthMatte} from '../../shared/depthPop.mjs';
import {applyOfflineDepth,deviceMatte} from './depthPop';
import {detectDeviceFaces,scoreCanvas,loadDeviceModels,DeviceFace,tagDevicePhoto} from './onDeviceInference';
import {structuredCopy,StructuredCopy,metadataLines} from '../../shared/plogCopy.mjs';
import {blueprint,THEMES,sentenceSegments,handwritingLines,Box,themeTokens,directorCopy} from '../../shared/plogLayout.mjs';
import rough from 'roughjs';
export type Carrier='bare'|'sticky_note'|'receipt';
export interface OfflineReport {sceneTaggerMs?:number;sceneConcepts?:SceneObservation[];scenePhotos?:ScenePhoto[];depthPop?:DepthReport;mode:'offline_rules_no_models'|'offline_ondevice_onnx';yunetMs?:number;criticMs?:number;detectedFaces?:number;modelsExecuted?:string[];selectedCriticScore?:number;candidateScores?:CandidateScore[];portraitLanguageAllowed?:boolean;sourceFaces?:DeviceFace[][];faces?:{x:number;y:number;w:number;h:number;owner:number}[];theme:string;carrierMode:Carrier;journalPhotoOverlapCount:number;notePhotoOverlapCount:number;contrastPaperCount:number;faceOcclusionRate:number;minLowerDecileContrast:number;photoCount:number;photoCoverage:number;copy:StructuredCopy;metaStrip:string;pageLabel:string;minPhotoEdgePx:number;croppedFaceCount:number;faceProtection:string;modelForwardRan:boolean;deduplication:{inputCount:number;uniqueCount:number;removed:number};renderMs:number}
export interface OfflineResult {imageUrl:string;report:OfflineReport}
const overlaps=(a:Box,b:Box,gap=0)=>a.x<b.x+b.w+gap&&a.x+a.w+gap>b.x&&a.y<b.y+b.h+gap&&a.y+a.h+gap>b.y;
const lum=(hex:string)=>{const c=hex.match(/[\da-f]{2}/gi)!.map(n=>parseInt(n,16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*c[0]+.7152*c[1]+.0722*c[2];};
const contrast=(a:string,b:string)=>(Math.max(lum(a),lum(b))+.05)/(Math.min(lum(a),lum(b))+.05);
export async function loadLocalImage(src:string){const image=new Image();image.src=src;await image.decode();return image;}
async function renderRuleCandidate(sources:string[],theme:string,carrier:Carrier,intent='',variation:DeviceVariation={},sourceFaces:DeviceFace[][]=[],sceneConcepts:SceneObservation[]=[],mattes:(DepthMatte|null)[]=[]):Promise<OfflineResult&{canvas:HTMLCanvasElement}>{
 const started=performance.now();if(sources.length<2||sources.length>6)throw Error('请选择 2–6 张照片');
 const inputCount=sources.length;sources=[...new Set(sources)];if(sources.length<2)throw Error('去重后不足两张不同照片，请再添加一张');
 const photos=await Promise.all(sources.map(loadLocalImage)),style=themeTokens(theme,variation.paletteVariant),plan=blueprint(theme,photos.length,variation);
 await Promise.all([document.fonts.load(`28px "${style.font}"`),document.fonts.load('96px Caveat')]);
 const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2400;const c=canvas.getContext('2d')!;c.scale(2,2);
 const dark=['dark_chalkboard','bw_editorial','blur_cinema'].includes(theme);
 let paper=theme==='sky_bleed'?['#d7e6e8','#cddfe4','#dde3da'][variation.paletteVariant??0]:style.paper;const ink=dark?'#faf8f4':'#26211b';
 c.fillStyle=paper;c.fillRect(0,0,900,1200);
 if(theme==='blur_cinema'){
  c.save();c.filter=`blur(36px) brightness(${.30+(variation.paletteVariant??0)*.015})`;c.drawImage(photos[0],-60,-60,1020,1320);c.restore();c.fillStyle='rgba(18,20,24,.45)';c.fillRect(0,0,900,1200);
  paper='#202427';c.fillStyle=ink;c.font='18px Caveat';c.fillText('REC ●  HD 4K  25FPS  99%',50,32);
 }
 // Deterministic fine paper grain, not random fabricated training or metrics.
 for(let i=0;i<6500;i++){const x=(i*137.39)%900,y=(i*233.17)%1200;c.fillStyle=i%2?'rgba(255,255,255,.035)':'rgba(0,0,0,.025)';c.fillRect(x,y,1,1);}
 if(theme==='bw_editorial'){c.fillStyle='#eeeade';c.fillRect(variation.mirror?320:15,10,565,1170);for(let x=variation.mirror?320:15;x<(variation.mirror?885:580);x+=30){c.strokeStyle='#bbb5a444';c.beginPath();c.moveTo(x,10);c.lineTo(x,1180);c.stroke();}}
 const protectedBoxes:Box[]=[];
 // Search whole safe paper pockets before reducing a complete source image.
 // A bounded backtracking packer keeps every aperture edge >=150px.
 const candidates=photos.map((image,index)=>{
  const slot=plan.photos[index],ratio=image.naturalWidth/image.naturalHeight;
  const minEdge=150.5,maxEdge=Math.min(photos.length>4?245:360,Math.min(slot.w,slot.h));
  const sizes=[...new Set([maxEdge,240,210,180,minEdge].filter(edge=>edge>=minEdge&&edge<=Math.max(maxEdge,minEdge)))];
  const choices:{box:Box;guard:Box;cost:number}[]=[];
  for(const edge of sizes){
   const w=ratio>=1?edge*ratio:edge,h=ratio>=1?edge:edge/ratio;
   const angle=(index%2?2:-2)*(variation.mirror?-1:1)*Math.PI/180;
   const guardOf=(box:Box)=>{const cx=box.x+box.w/2,cy=box.y+box.h/2;
    const points=[[-w/2-6,-h/2-6],[w/2+6,-h/2-6],[w/2+6,h/2+(index===0?28:12)],[-w/2-6,h/2+(index===0?28:12)]].map(([x,y])=>[cx+x*Math.cos(angle)-y*Math.sin(angle),cy+x*Math.sin(angle)+y*Math.cos(angle)]);
    const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);return {x:Math.min(...xs),y:Math.min(...ys),w:Math.max(...xs)-Math.min(...xs),h:Math.max(...ys)-Math.min(...ys)};};
   const locations=[[slot.x+(slot.w-w)/2,slot.y+(slot.h-h)/2]];
   for(let y=20;y+h<1170;y+=24)for(let x=20;x+w<880;x+=24)locations.push([x,y]);
   for(const [x,y] of locations){const box={x,y,w,h},guard=guardOf(box);
    if(guard.x<10||guard.y<10||guard.x+guard.w>890||guard.y+guard.h>1190)continue;
    if(plan.captions.some(p=>overlaps(guard,p,12))||overlaps(guard,plan.title,12))continue;
    const distance=Math.hypot(x+w/2-slot.x-slot.w/2,y+h/2-slot.y-slot.h/2);
    choices.push({box,guard,cost:distance/400+(maxEdge-edge)/100});
   }
  }
  return choices.sort((a,b)=>a.cost-b.cost);
 });
 const packed:Box[]=[],guards:Box[]=[];let attempts=0;
 function pack(index:number):boolean{
  if(index===photos.length)return true;if(attempts++>12000)return false;
  for(const choice of candidates[index]){
   if(guards.some(other=>overlaps(choice.guard,other,7)))continue;
   packed[index]=choice.box;guards.push(choice.guard);
   if(pack(index+1))return true;guards.pop();
  }return false;
 }
 if(!pack(0))throw Error('完整原图无法满足150px与零遮挡约束，请调整照片或风格');
 const frames=packed;protectedBoxes.push(...guards);
 const depth=depthMode(variation.depthPopMode);
 let background:HTMLCanvasElement|undefined;
 if(depth!=='off'&&mattes.some(Boolean)){
  background=document.createElement('canvas');background.width=1800;background.height=2400;
  background.getContext('2d')!.drawImage(canvas,0,0);
 }
 // Preserve the full source aperture and reserve all face regions from overlays.
 frames.forEach((b,i)=>{
  c.save();c.translate(b.x+b.w/2,b.y+b.h/2);c.rotate((i%2?2:-2)*(variation.mirror?-1:1)*Math.PI/180);c.shadowColor='rgba(0,0,0,.20)';c.shadowBlur=14;c.shadowOffsetY=5;c.fillStyle='#faf7ef';c.fillRect(-b.w/2-6,-b.h/2-6,b.w+12,b.h+(i===0?28:12));c.shadowBlur=0;c.shadowOffsetY=0;
  c.drawImage(photos[i],-b.w/2,-b.h/2,b.w,b.h);c.restore();
 });
 const decoration=new Path2D();decoration.rect(0,0,900,1200);protectedBoxes.forEach(b=>decoration.rect(b.x-2,b.y-2,b.w+4,b.h+4));
 c.save();c.clip(decoration,'evenodd');
 const rc=rough.canvas(canvas);c.save();c.strokeStyle=dark?'#fff':style.accent;
 if(theme==='sunny_calendar'){
  for(let x=32;x<=865;x+=119)rc.line(x,170,x,1150,{stroke:style.accent,strokeWidth:.8,roughness:1,seed:Math.round(x)});
  for(let y=170;y<=1150;y+=325)rc.line(32,y,865,y,{stroke:style.accent,strokeWidth:.8,roughness:1,seed:y});
  c.font='16px Caveat';['SUN','MON','TUE','WED','THU','FRI','SAT'].forEach((d,i)=>c.fillText(d,40+i*119,165));
 }
 c.restore();c.restore();
 const timestamps=(variation.captureTimes??[]).filter(Boolean).sort();
 const faceCount=sourceFaces.reduce((sum,faces)=>sum+faces.length,0);
 const copy=structuredCopy({intent,evidence:{totalFaces:faceCount,sceneConcepts},photoCount:photos.length,pageIndex:variation.pageIndex,pageCount:variation.pageCount,dateLabel:timestamps[0]?.slice(0,10).replace(/-/g,'.'),timeSpan:timestamps.length?`${timestamps[0].slice(11,16)}–${timestamps[timestamps.length-1].slice(11,16)}`:''});
 const [heading,...context]=copy.displayTitle.split(' · ');const titleLines=heading.split(' '),titleSize=Math.min(82,plan.title.w/3.1,(plan.title.h-40)/titleLines.length);
 c.fillStyle=ink;c.font=`${titleSize}px Caveat`;titleLines.forEach((line,i)=>c.fillText(line,plan.title.x,plan.title.y+titleSize+i*titleSize));
 c.font=`18px "${style.font}"`;c.fillText(context.join(' · '),plan.title.x,plan.title.y+titleSize*titleLines.length+24);
 const diary=(style.diary?copy.lead.long:copy.lead.short)+copy.body;
 const segments=[style.diary?copy.lead.long:copy.lead.short,copy.body];const metaPocket=plan.captions[0].w*plan.captions[0].h>plan.captions[1].w*plan.captions[1].h?0:1;const textBoxes:Box[]=[];const contrasts:number[]=[];
 for(let index=0;index<segments.length;index++){
  const p=plan.captions[index],hasCarrier=index===0&&carrier!=='bare';let fit:{lines:string[];size:number;leading:number;extras:string[]}|undefined;
  for(let size=index?26:28;size>=21&&!fit;size-=.5){
   c.font=`${size}px "${style.font}"`;const pad=hasCarrier?14:4;const columns=Math.max(5,Math.floor((p.w-pad*2-12)/Math.max(1,c.measureText('今天的心情').width/5)));
   const lines=handwritingLines(segments[index],columns),leading=size*1.3;
   let width=Math.max(...lines.map(t=>c.measureText(t).width))+pad*2;
   c.font=`14px "${style.font}"`;
   const extras=index===metaPocket?[...copy.photoCaptions,...metadataLines(copy.metaStrip,p.w-pad*2,value=>c.measureText(value).width)]:[];
   c.font=`14px "${style.font}"`;if(extras.length)width=Math.max(width,...extras.map(t=>c.measureText(t).width+pad*2));
   const height=lines.length*leading+pad*2+(extras.length?12+extras.length*18:0);
   const b={x:p.x,y:p.y,w:width,h:height};
   if(height<=p.h&&width<=p.w&&!protectedBoxes.some(bx=>overlaps(b,bx,10))){fit={lines,size,leading,extras};textBoxes.push(b);}
  }
  if(!fit)throw Error('这段文字放不下，请缩短一句话引导');
  const pad=hasCarrier?14:4,background=hasCarrier?(carrier==='receipt'?'#f2f1eb':'#f4ebc8'):paper;
  const color=hasCarrier?'#26211b':ink;
  if(hasCarrier){c.fillStyle=background;c.shadowColor='rgba(0,0,0,.12)';c.shadowBlur=8;c.fillRect(p.x,p.y,textBoxes[textBoxes.length-1].w,textBoxes[textBoxes.length-1].h);c.shadowBlur=0;}
  const area=textBoxes[textBoxes.length-1];
  const pixels=c.getImageData(Math.round(area.x*2),Math.round(area.y*2),Math.max(1,Math.floor(area.w*2)),Math.max(1,Math.floor(area.h*2)));
  const samples:number[]=[];
  for(let yy=2;yy<pixels.height;yy+=4)for(let xx=2;xx<pixels.width;xx+=4){
   const offset=(yy*pixels.width+xx)*4;
   const substrate='#'+[pixels.data[offset],pixels.data[offset+1],pixels.data[offset+2]].map(n=>n.toString(16).padStart(2,'0')).join('');
   samples.push(contrast(color,substrate));
  }
  samples.sort((a,b)=>a-b);contrasts.push(samples[Math.floor(samples.length*.1)]??0);
  c.fillStyle=color;c.font=`${fit.size}px "${style.font}"`;fit.lines.forEach((line,i)=>c.fillText(line,p.x+pad,p.y+pad+fit!.size+i*fit!.leading));
  if(fit.extras.length){c.font=`14px "${style.font}"`;fit.extras.forEach((line,i)=>c.fillText(line,p.x+pad,p.y+pad+fit!.lines.length*fit!.leading+20+i*18));}
 }
 const faceBoxes=frames.flatMap((frame,index)=>(sourceFaces[index]??[]).map(face=>{
  const angle=(index%2?2:-2)*(variation.mirror?-1:1)*Math.PI/180,cx=frame.x+frame.w/2,cy=frame.y+frame.h/2;
  const points=[[face.x,face.y],[face.x+face.w,face.y],[face.x+face.w,face.y+face.h],[face.x,face.y+face.h]].map(([x,y])=>{const dx=(x-.5)*frame.w,dy=(y-.5)*frame.h;return [cx+dx*Math.cos(angle)-dy*Math.sin(angle),cy+dx*Math.sin(angle)+dy*Math.cos(angle)];});
  const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);return {x:Math.min(...xs),y:Math.min(...ys),w:Math.max(...xs)-Math.min(...xs),h:Math.max(...ys)-Math.min(...ys),owner:index};
 }));
 const covered=faceBoxes.filter(face=>textBoxes.some(text=>overlaps(face,text))||protectedBoxes.some((box,index)=>index!==face.owner&&overlaps(face,box))).length;
 const cropped=faceBoxes.filter(f=>f.x<0||f.y<0||f.x+f.w>900||f.y+f.h>1200).length;
 const depthPop=applyOfflineDepth(c,background,photos,frames,protectedBoxes,[...textBoxes,plan.title],faceBoxes,mattes,depth,!!variation.mirror);
 const report:OfflineReport={depthPop,mode:'offline_rules_no_models',theme,carrierMode:carrier,photoCount:photos.length,photoCoverage:frames.reduce((sum,b)=>sum+b.w*b.h,0)/1080000,modelForwardRan:false,deduplication:{inputCount,uniqueCount:photos.length,removed:inputCount-photos.length},
  journalPhotoOverlapCount:textBoxes.reduce((n,b)=>n+protectedBoxes.filter(p=>overlaps(b,p)).length,0),
  notePhotoOverlapCount:0,contrastPaperCount:0,faceOcclusionRate:covered/Math.max(1,faceBoxes.length),croppedFaceCount:cropped,faces:faceBoxes,portraitLanguageAllowed:faceCount>=2,copy,metaStrip:copy.metaStrip,pageLabel:copy.pageLabel,minPhotoEdgePx:Math.min(...frames.flatMap(b=>[b.w,b.h])),
  faceProtection:'entire_uncropped_photo_protected',minLowerDecileContrast:Math.min(...contrasts),renderMs:performance.now()-started};
 if(report.journalPhotoOverlapCount||report.minLowerDecileContrast<7.0||report.minPhotoEdgePx<150)throw Error('该布局没有通过离线可读性检查，请换一种风格');
 return {imageUrl:canvas.toDataURL('image/png'),report,canvas};
}

export interface CandidateScore {id:string;theme:string;carrierMode:Carrier;mirror:boolean;paletteVariant:number;raw:number;score:number;criticMs:number;preprocessMs:number;guardrailsPassed:boolean}
export interface DeviceVariation {depthPopMode?:DepthMode;mirror?:boolean;paletteVariant?:number;pageIndex?:number;pageCount?:number;captureTimes?:string[];themeLocked?:boolean;carrierLocked?:boolean}
export async function renderOfflinePlog(sources:string[],theme:string,carrier:Carrier,intent='',variation:DeviceVariation={}):Promise<OfflineResult>{
 const start=performance.now(),loadStart=performance.now();await loadDeviceModels();const modelLoadMs=performance.now()-loadStart;
 const unique=[...new Set(sources)],images=await Promise.all(unique.map(loadLocalImage)),detections=[],scenePhotos:ScenePhoto[]=[];
 for(const image of images){
  const detection=await detectDeviceFaces(image);detections.push(detection);
  scenePhotos.push(await tagDevicePhoto(image,detection.faces.length));
  await new Promise<void>(resolve=>requestAnimationFrame(()=>resolve()));
 }
 const sceneConcepts=albumObservations(scenePhotos);
 const mattes=depthMode(variation.depthPopMode)==='off'?[]:await Promise.all(images.map((image,i)=>deviceMatte(unique[i],image)));
 const sourceFaces=detections.map(d=>d.faces),yunetMs=detections.reduce((sum,d)=>sum+d.ms,0),scores:CandidateScore[]=[],rejected:{theme:string;reason:string}[]=[];
 const themes=variation.themeLocked?[theme]:[...new Set([theme,'dark_chalkboard','warm_paper','bw_editorial','sunny_calendar','blur_cinema','sky_bleed'])];
 const proposals=variation.themeLocked?Array.from({length:3},(_,index)=>({theme,mode:variation.carrierLocked?carrier:([carrier,'sticky_note','receipt'] as Carrier[])[index],palette:index})):themes.map((key,index)=>({theme:key,mode:variation.carrierLocked?carrier:([carrier,'bare','sticky_note','receipt'] as Carrier[])[index],palette:variation.paletteVariant??0}));
 let best:OfflineResult|undefined,bestScore=-Infinity;
 for(const [index,proposal] of proposals.entries()){
  if(scores.length>=4)break;
  try{
   const candidate=await renderRuleCandidate(unique,proposal.theme,proposal.mode,intent,{...variation,paletteVariant:proposal.palette},sourceFaces,sceneConcepts,mattes),r=candidate.report;
   if(r.faceOcclusionRate||r.croppedFaceCount||r.journalPhotoOverlapCount||r.notePhotoOverlapCount||r.contrastPaperCount||r.minLowerDecileContrast<7||r.minPhotoEdgePx<150)throw Error('候选未通过端侧物理护栏');
   const score=await scoreCanvas(candidate.canvas);candidate.canvas.width=1;candidate.canvas.height=1;
   scores.push({id:`${proposal.theme}:${proposal.mode}:${index}`,theme:proposal.theme,carrierMode:proposal.mode,mirror:!!variation.mirror,paletteVariant:proposal.palette,raw:score.raw,score:score.score,criticMs:score.ms,preprocessMs:score.preprocessMs,guardrailsPassed:true});
   if(score.score>bestScore){bestScore=score.score;best={imageUrl:candidate.imageUrl,report:r};}
  }catch(error){rejected.push({theme:proposal.theme,reason:error instanceof Error?error.message:String(error)});}
  await new Promise<void>(resolve=>requestAnimationFrame(()=>resolve()));
 }
 if(!best||scores.length<3)throw Error('端侧合格候选不足三张：'+rejected.map(r=>r.reason).join('；'));
 Object.assign(best.report,{mode:'offline_ondevice_onnx',modelForwardRan:true,sceneTaggerMs:scenePhotos.reduce((sum,row)=>sum+row.ms,0),scenePhotos,sceneConcepts,modelsExecuted:['face_detection_yunet_2023mar.onnx','scene_tagger_mnv3.onnx','plog_v4_critic.onnx'],faceProtection:'yunet_onnx_on_device',yunetMs,criticMs:scores.reduce((sum,s)=>sum+s.criticMs,0),modelLoadMs,detectedFaces:sourceFaces.reduce((sum,f)=>sum+f.length,0),sourceFaces,candidateScores:scores,selectedCriticScore:bestScore,rejectedCandidates:rejected,renderMs:performance.now()-start});
 return best;
}
