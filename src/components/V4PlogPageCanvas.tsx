import type {DepthMode,DepthReport} from '../../shared/depthPop.mjs';
import type {SceneObservation} from '../../shared/sceneEvidence.mjs';
import {balancedPages} from '../../shared/plogLayout.mjs';
import {AppearancePicker,DepthPicker,CraftSheet,EvidenceChip,PageDots,SlidingSegmented,CRAFT_THEMES} from './AppleCraftControls';
import React,{useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {RotateCw,Download,Palette,Users,Ellipsis,Plus,SlidersHorizontal} from 'lucide-react';
import {PlogPageCanvasProps} from './PlogPageCanvas';
import {TEAM_MEMBERS} from '../data/mock_activity';
const themes:Record<string,string>={dark_chalkboard:'墨绿黑板',bw_editorial:'黑白杂志',warm_paper:'暖纸拼贴',blur_cinema:'模糊电影',sunny_calendar:'晴日日历',sky_bleed:'天空留白'};
const button='apple-press rounded-full border border-black/[.06] bg-white/60 px-4 py-2 text-xs text-stone-700 disabled:opacity-40';
type CarrierMode='auto'|'bare'|'sticky_note'|'receipt';
const carriers:Record<CarrierMode,string>={auto:'自动',bare:'纯手写',sticky_note:'便签',receipt:'票根'};
interface Face{owner:number;x:number;y:number;w:number;h:number}
interface Candidate{imageUrl:string;themeKey:string;theme:string;criticScore:number;routerProbability:number;photoCoverage:number;faceOcclusionRate:number;photoIds?:string[];variationSignature:string;mirror:boolean;paletteVariant:number;carrierMode:Exclude<CarrierMode,'auto'>;report:{faces:Face[];minLowerDecileContrast:number;journalPhotoOverlapCount:number;notePhotoOverlapCount:number;depthPop?:DepthReport;sceneConcepts?:SceneObservation[]}}
export function V4PlogPageCanvas(props:PlogPageCanvasProps){
 const {project,storyline,perspective,plans,onSnapshot,onReady,onNotify}=props;
 const [candidate,setCandidate]=useState<Candidate>();const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [zoom,setZoom]=useState(false);const [page,setPage]=useState(0);
 const [appearance,setAppearance]=useState(false),[depthPopMode,setDepthPopMode]=useState<DepthMode>('auto');
 const [lockedTheme,setLockedTheme]=useState<string>();
 const recentPairs=useRef<string[]>([]);
 const [carrierMode,setCarrierMode]=useState<CarrierMode>('auto');
 const [draft,setDraft]=useState(storyline.plogPrompt??'');
 useEffect(()=>setDraft(storyline.plogPrompt??''),[storyline.plogPrompt]);
 const signatures=useRef<string[]>([]),variation=useRef(0);
 const history=useRef<string[]>([]);const cache=useRef(new Map<string,Candidate>());const board=useRef<HTMLDivElement>(null);const requestId=useRef(0);
 const chosen=useMemo(()=>[...new Set(storyline.selectedPhotoIds)].flatMap(id=>project.photos.filter(p=>p.id===id)),[storyline.selectedPhotoIds,project.photos]);
 const pages=balancedPages(chosen),pageCount=Math.max(1,pages.length);
 const previousCount=useRef(chosen.length);
 useEffect(()=>{if(chosen.length>previousCount.current)setPage(pageCount-1);previousCount.current=chosen.length;},[chosen.length,pageCount]);
 const photos=pages[Math.min(page,pageCount-1)]??[];
 const plan=plans.find(p=>p.member===perspective);const hero=plan?.heroPhoto??photos.find(p=>storyline.roleOverrides[p.id]==='hero')?.id;
 const body=JSON.stringify({carrierMode,depthPopMode,themeKey:lockedTheme,pageIndex:page,pageCount,title:storyline.generatedTitle,event:project.title,tags:[storyline.tag,storyline.moodTone,...photos.map(p=>p.groupName)].filter(Boolean),userIntent:storyline.plogPrompt??'',perspective:plan,photos:photos.map(photo=>({id:photo.id,url:photo.url,capturedAt:photo.capturedAt,preferred:photo.id===hero,uploaderId:photo.uploaderId,memberName:TEAM_MEMBERS[photo.uploaderId]?.name,caption:storyline.photoCaptions[photo.id]??''}))});
 const generate=useCallback(async(switchVersion=false,themeKey?:string)=>{
  if(JSON.parse(body).photos.length<2){setCandidate(undefined);setBusy(false);return;}
  const id=++requestId.current;
  if(!switchVersion&&!themeKey&&cache.current.has(body)){setCandidate(cache.current.get(body));setBusy(false);setError('');return;}
  setBusy(true);setError('');
  try{
   const response=await fetch('/api/plog_v4',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...JSON.parse(body),excludeThemes:switchVersion&&!lockedTheme?history.current.slice(0,2):[],excludeThemeCarrierPairs:switchVersion&&!lockedTheme?recentPairs.current:[],variationSeed:(switchVersion?++variation.current:variation.current)+page*3,excludeSignatures:switchVersion?signatures.current:[],themeKey:themeKey??lockedTheme})});
   const data=await response.json();if(!response.ok||!data.selected)throw Error(data.error||'V4 生成失败');
   if(id!==requestId.current)return;
   const next:Candidate=data.selected;setCandidate(next);recentPairs.current=[`${next.themeKey}:${next.carrierMode}`,...recentPairs.current].slice(0,8);signatures.current=[next.variationSignature,...signatures.current].filter(Boolean).slice(0,90);cache.current.set(body,next);if(cache.current.size>64)cache.current.delete(cache.current.keys().next().value!);history.current=[next.themeKey,...history.current.filter(t=>t!==next.themeKey)].slice(0,6);
   onReady([perspective]);if(data.deduplication.removed.length)onNotify(`已合并 ${data.deduplication.removed.length} 张相同照片或裁切副本。`);
  }catch(e){if(e instanceof TypeError)window.dispatchEvent(new Event('shiye-backend-unavailable'));if(id===requestId.current)setError(e instanceof Error?e.message:'生成失败');}
  finally{if(id===requestId.current)setBusy(false);}
 },[body,candidate?.themeKey,perspective,onReady,onNotify,lockedTheme,page]);
 useEffect(()=>{history.current=[];signatures.current=[];variation.current=0;setCandidate(undefined);void generate();return()=>{requestId.current++;};},[body]);
 const privacyKey=JSON.stringify(props.privacyFaces??[]);
 const raster=useCallback(async(excluded:string[]=[])=>{
  if(!candidate)throw Error('画布尚未就绪');let current=candidate;
  if(excluded.length){
   const request=JSON.parse(body);request.photos=request.photos.filter((p:{id:string})=>!excluded.includes(p.id));
   if(request.photos.length<2)throw Error('移除私密照片后不足两张，无法安全导出');
   const response=await fetch('/api/plog_v4',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...request,themeKey:candidate.themeKey,carrierMode:candidate.carrierMode})});const result=await response.json();if(!response.ok)throw Error(result.error);current=result.selected;
  }
  const image=new Image();image.src=current.imageUrl;await image.decode();const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2400;const ctx=canvas.getContext('2d')!;ctx.drawImage(image,0,0);
  const privateIds=new Set((props.privacyFaces??[]).map(f=>f.photoId));
  for(const f of current.report.faces??[]){if(!privateIds.has(current.photoIds?.[f.owner]??''))continue;const x=(f.x+f.w/2)*2,y=(f.y+f.h/2)*2,r=Math.hypot(f.w,f.h)*1.1;ctx.fillStyle='#e8bd59';ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill();ctx.fillStyle='#37342c';for(const dx of [-.28,.28]){ctx.beginPath();ctx.arc(x+r*dx,y-r*.15,r*.07,0,Math.PI*2);ctx.fill();}ctx.strokeStyle='#37342c';ctx.lineWidth=3;ctx.beginPath();ctx.arc(x,y,r*.4,.15*Math.PI,.85*Math.PI);ctx.stroke();}
  return canvas.toDataURL('image/png');
 },[candidate,body,privacyKey]);
 const download=useCallback(async(excluded:string[]=[])=>{const url=await raster(excluded);const link=document.createElement('a');link.href=url;link.download=`${storyline.generatedTitle}-拾页V4.png`;link.click();},[raster,storyline.generatedTitle]);
 useEffect(()=>{
  if(!candidate){onSnapshot(null);return;}
  onSnapshot({title:storyline.generatedTitle,photos,exportPng:download,renderPng:()=>raster(),width:900,height:1200,stops:photos.map(()=>[0,0,900,1200])});
  return()=>onSnapshot(null);
 },[candidate,download,raster,body]);
 return <section aria-label="V4 手账画布" className="pb-8">
  <form className="v52-context-bar" onSubmit={e=>{e.preventDefault();if(draft===(storyline.plogPrompt??''))void generate(true);else props.onUpdatePrompt(draft);}}><input aria-label="一句话背景" placeholder="补一句背景或心情，如：开心且累，跟老朋友出来玩" maxLength={110} value={draft} onChange={e=>setDraft(e.target.value)}/><button aria-label="按背景重新编排" disabled={busy||chosen.length<2}><RotateCw size={18}/></button></form>
  {pageCount>1&&<div className="v53-page-switch" aria-label="手账分页"><button aria-label="上一页手账" disabled={busy||page===0} onClick={()=>setPage(page-1)}>‹</button><span>第 {page+1} / {pageCount} 页</span><button aria-label="下一页手账" disabled={busy||page>=pageCount-1} onClick={()=>setPage(page+1)}>›</button></div>}
  <span className="v51-generation-status" role="status">{busy?'正在结合背景整理这一页…':''}</span>
  <CraftSheet open={appearance} onClose={()=>setAppearance(false)} title="微调"><AppearancePicker theme={candidate?.themeKey??'warm_paper'} carrier={carrierMode} busy={busy} onTheme={key=>setLockedTheme(key)} onCarrier={mode=>setCarrierMode(mode as CarrierMode)}><DepthPicker value={depthPopMode} busy={busy} onChange={setDepthPopMode}/></AppearancePicker><button className="v52-member-trigger" onClick={()=>{setLockedTheme(undefined);setCarrierMode('auto');}}>恢复自动主题与载体</button><div className="v52-members" role="group" aria-label="成员视角">{[{member:'all',name:'大家一起'},...plans].map(p=><button key={p.member} aria-pressed={perspective===p.member} onClick={()=>window.dispatchEvent(new CustomEvent('shiye-choose-member',{detail:p.member}))}><span style={{background:p.member==='all'?'#9aab99':Object.values(TEAM_MEMBERS).find(m=>m.id===p.member)?.avatarColor}}>{p.name[0]}</span>{p.name}</button>)}</div><button className="v52-member-trigger" disabled={!candidate} onClick={()=>{setAppearance(false);window.dispatchEvent(new Event('shiye-privacy-export'));}}><Download size={16}/>隐私导出</button></CraftSheet>

  <div className="v51-canvas-stage"><div className="v51-ambient-halo" style={{background:CRAFT_THEMES[candidate?.themeKey??'warm_paper'].halo}}/>
  {error&&<div role="alert" className="mb-3 rounded-2xl bg-white/70 p-4 text-sm">{error}<button className={`${button} ml-3`} onClick={()=>void generate()}>重试</button></div>}
  <div ref={board} aria-busy={busy} className="relative overflow-hidden rounded-[3px] shadow-xl" style={{aspectRatio:'3 / 4',background:'#e7e3db'}} onClick={()=>{if(window.matchMedia('(max-width:600px)').matches&&!props.penActive){setZoom(true);return;}if(!props.penActive&&photos[0])props.onPhotoPick(photos[0]);}}>
   {candidate&&<img key={candidate.imageUrl} data-v4-preview data-theme={candidate.themeKey} src={candidate.imageUrl} onError={()=>{cache.current.delete(body);void generate(false,candidate.themeKey);}} alt={`${candidate.theme}手账`} className={`v51-photo-arrive h-full w-full object-contain ${busy?'opacity-70':''}`}/>}
   {!candidate&&<div className="absolute inset-0 flex items-center justify-center text-sm text-stone-500">{busy?'正在生成 V4 手账…':'照片会在这里组成手账'}</div>}

  </div>
  </div>
  {candidate&&<div data-v4-score className="v51-evidence-wrap"><EvidenceChip contrast={candidate.report.minLowerDecileContrast} faceRate={candidate.faceOcclusionRate} overlap={candidate.report.journalPhotoOverlapCount+candidate.report.notePhotoOverlapCount} rows={[
   ['本地看图',candidate.report.sceneConcepts?.map(item=>item.label).join(' / ')||'画面概念未达到置信阈值'],
   ['主体破框',candidate.report.depthPop?.enabled?`已启用 · ${candidate.report.depthPop.protrusionPx} px`:candidate.report.depthPop?.mode==='off'?'已关闭':'标准相框'],
   ['Critic 评分',candidate.criticScore.toFixed(2)],['路由概率',`${(candidate.routerProbability*100).toFixed(1)}%`],['照片占比',`${(candidate.photoCoverage*100).toFixed(1)}%`],['实像素 P10 对比度',`${candidate.report.minLowerDecileContrast.toFixed(1)}:1`],['当前载体',carriers[candidate.carrierMode]],['当前引擎','端边协同 · 本地模型']
  ]}/></div>}
  <div className="v51-cockpit v52-dock apple-liquid-glass" aria-label="创作工具"><button aria-label="补照片" onClick={()=>window.dispatchEvent(new Event('shiye-add-photos'))}><Plus size={20}/><span>补照片</span></button><button aria-label="再换一版" disabled={busy||!candidate} onClick={()=>void generate(true)}><RotateCw size={20}/><span>再换一版</span></button><button aria-label="微调" onClick={()=>setAppearance(true)}><SlidersHorizontal size={20}/><span>微调</span></button><button aria-label="导出高清" disabled={busy||!candidate} onClick={()=>void download().catch(e=>onNotify(e.message))}><Download size={20}/><span>导出高清</span></button></div>
  {zoom&&candidate&&<div className="v5-zoom" role="dialog" aria-label="手账大图"><button onClick={()=>setZoom(false)}>关闭</button><img src={candidate.imageUrl} onError={()=>{cache.current.delete(body);void generate(false,candidate.themeKey);}} alt="手账大图"/></div>}
 </section>;
}
