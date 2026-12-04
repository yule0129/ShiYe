import type {DepthMode} from '../../shared/depthPop.mjs';
import {AppearancePicker,DepthPicker,CraftSheet,EvidenceChip,PageDots,CRAFT_THEMES} from '../components/AppleCraftControls';
import {Palette,Plus,Download,RotateCw,SlidersHorizontal} from 'lucide-react';
import {useEffect,useRef,useState} from 'react';
import {THEMES,balancedPages,readExifCaptureTime} from '../../shared/plogLayout.mjs';
import {renderOfflinePlog,OfflineResult,Carrier} from '../offline/offlinePlogEngine';
const labels:Record<string,string>={dark_chalkboard:'墨绿黑板',bw_editorial:'黑白杂志',warm_paper:'暖纸拼贴',blur_cinema:'模糊电影',sunny_calendar:'晴日日历',sky_bleed:'天空留白'};
export function OfflineStudio({initialPhotos=[],active=true}:{initialPhotos?:string[];active?:boolean}){
 const [page,setPage]=useState(0),[variant,setVariant]=useState(0);
 const locks=useRef({theme:false,carrier:false});
 const captureDates=useRef<Record<string,string>>({});
 function balancedSources(urls:string[]){return balancedPages(urls.map(url=>({url,capturedAt:captureDates.current[url]}))).map(group=>group.map(item=>item.url));}
 const generation=useRef(0),filesInput=useRef<HTMLInputElement>(null);
 const [appearance,setAppearance]=useState(false),[depthPopMode,setDepthPopMode]=useState<DepthMode>('auto');
 const [photos,setPhotos]=useState<string[]>([]),[result,setResult]=useState<OfflineResult>(),[theme,setTheme]=useState('warm_paper'),[carrier,setCarrier]=useState<Carrier>('bare'),[intent,setIntent]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[zoom,setZoom]=useState(false);
 async function render(nextTheme=theme,nextCarrier=carrier,sources=balancedSources(photos)[page]??[],seed=variant,pageIndex=page,pageCount=balancedSources(photos.length?photos:sources).length,nextDepth=depthPopMode){
  if(sources.length<2)return;const token=++generation.current;setBusy(true);setError('');
  try{const next=await renderOfflinePlog(sources,nextTheme,nextCarrier,intent,{mirror:!!((seed+pageIndex)%2),paletteVariant:Math.floor(seed/2)%3,pageIndex,pageCount,captureTimes:sources.map(src=>captureDates.current[src]).filter(Boolean),themeLocked:locks.current.theme,carrierLocked:locks.current.carrier,depthPopMode:nextDepth});if(token===generation.current){setResult(next);setTheme(next.report.theme);setCarrier(next.report.carrierMode);}}catch(e){if(token===generation.current)setError(e instanceof Error?e.message:'离线排版失败');}finally{if(token===generation.current)setBusy(false);}
 }
 useEffect(()=>{if(active&&photos.length===0&&initialPhotos.length>=2){const sources=initialPhotos.slice(0,6);setPhotos(sources);void render(theme,carrier,sources);}},[active,initialPhotos]);
 async function select(files:FileList|null){
  if(!files)return;setError('');
  try{
   const picked=Array.from(files).slice(0,Math.max(0,20-photos.length));if(picked.some(f=>!f.type.startsWith('image/')||f.size>18*1024*1024))throw Error('请选择每张小于 18MB 的照片');
   const urls=await Promise.all(picked.map(file=>new Promise<string>((resolve,reject)=>{const r=new FileReader();r.onload=async()=>{const url=String(r.result),date=readExifCaptureTime(await file.arrayBuffer());if(date)captureDates.current[url]=date;resolve(url);};r.onerror=()=>reject(Error('图片读取失败'));r.readAsDataURL(file);})));const merged=[...photos,...urls].slice(0,20);const groups=balancedSources(merged),nextPage=groups.length-1,batch=groups[nextPage];setPhotos(merged);setPage(nextPage);await render(theme,carrier,batch,variant,nextPage,groups.length);
  }catch(e){setError(e instanceof Error?e.message:'图片读取失败');}
 }
 function download(){if(!result)return;const a=document.createElement('a');a.href=result.imageUrl;a.download='拾页-离线手账.png';a.click();}
 return <main className={`v5-offline-page ${result?'v51-has-page':''}`}>
  <header><h1>今天的片刻，留在这一页</h1>{!result&&<p>选择 2–6 张本地照片，断网也能排版与高清导出。</p>}</header>
  <label className="v5-action v5-file v51-upload">拍照 / 选相册<input ref={filesInput} data-offline-files type="file" accept="image/*" multiple onChange={e=>void select(e.target.files)}/></label>
  <CraftSheet open={appearance} onClose={()=>setAppearance(false)} title="微调"><AppearancePicker offline theme={theme} carrier={carrier} busy={busy} onTheme={key=>{locks.current.theme=true;setTheme(key);void render(key);}} onCarrier={key=>{locks.current.carrier=true;setCarrier(key as Carrier);void render(theme,key as Carrier);}}><DepthPicker value={depthPopMode} busy={busy} onChange={mode=>{setDepthPopMode(mode);void render(theme,carrier,undefined,variant,page,undefined,mode);}}/></AppearancePicker><PageDots page={page} count={balancedSources(photos).length} onChange={next=>{setPage(next);const batch=balancedSources(photos)[next];void render(theme,carrier,batch,variant,next,balancedSources(photos).length);}} disabled={busy}/></CraftSheet>
  <form className="v5-intent v51-intent" onSubmit={e=>{e.preventDefault();void render();}}><input aria-label="离线一句话引导" value={intent} maxLength={48} placeholder="补一句背景或心情，如：开心且累，跟老朋友出来玩" onChange={e=>setIntent(e.target.value)}/><button aria-label="重新编排" disabled={busy||photos.length<2}><RotateCw size={18}/></button></form>
  <div className="v51-cockpit v52-dock apple-liquid-glass" aria-label="创作工具"><button aria-label="补照片" onClick={()=>filesInput.current?.click()}><Plus size={20}/><span>补照片</span></button><button aria-label="再换一版" disabled={!result||busy} onClick={()=>{const next=variant+1;setVariant(next);const keys=Object.keys(CRAFT_THEMES),key=keys[next%keys.length];setTheme(key);void render(key,carrier,undefined,next);}}><RotateCw size={20}/><span>再换一版</span></button><button aria-label="微调" onClick={()=>setAppearance(true)}><SlidersHorizontal size={20}/><span>微调</span></button><button aria-label="导出高清" disabled={!result||busy} onClick={download}><Download size={20}/><span>导出高清</span></button></div>
  {balancedSources(photos).length>1&&<div className="v53-page-switch" aria-label="离线手账分页"><button aria-label="上一页手账" disabled={page===0||busy} onClick={()=>{const next=page-1;setPage(next);void render(theme,carrier,balancedSources(photos)[next],variant,next);}}>‹</button><span>第 {page+1} / {balancedSources(photos).length} 页</span><button aria-label="下一页手账" disabled={page===balancedSources(photos).length-1||busy} onClick={()=>{const next=page+1;setPage(next);void render(theme,carrier,balancedSources(photos)[next],variant,next);}}>›</button></div>}
  {busy&&<p role="status">正在本地排版…</p>}{error&&<p role="alert">{error}</p>}
  {result?<><div className="v51-canvas-stage"><div className="v51-ambient-halo" style={{background:CRAFT_THEMES[theme].halo}}/><button className="v5-preview-button v51-photo-arrive" key={result.imageUrl.slice(-80)} aria-label="放大离线手账" onClick={()=>setZoom(true)}><img data-offline-preview data-offline-report={JSON.stringify(result.report)} src={result.imageUrl} alt="本地离线手账"/></button></div><div className="v51-evidence-wrap"><EvidenceChip contrast={result.report.minLowerDecileContrast} faceRate={result.report.faceOcclusionRate} overlap={result.report.journalPhotoOverlapCount+result.report.notePhotoOverlapCount} rows={[
   ['端侧看图',result.report.sceneConcepts?.map(item=>item.label).join(' / ')||'画面概念未达到置信阈值'],
   ['SceneTagger',`${(result.report.sceneTaggerMs??0).toFixed(1)} ms · ${result.report.photoCount} 张`],
   ['主体破框',result.report.depthPop?.enabled?`已启用 · ${result.report.depthPop.protrusionPx} px`:result.report.depthPop?.mode==='off'?'已关闭':'标准相框'],
   ['Critic 评分',result.report.selectedCriticScore?.toFixed(3)??'未完成'],['端侧 YuNet',`${result.report.detectedFaces??0} 张人脸 · ${(result.report.yunetMs??0).toFixed(1)} ms`],['端侧 Critic',`${(result.report.criticMs??0).toFixed(1)} ms · ${result.report.candidateScores?.length??0} 个候选`],['照片占比',`${(result.report.photoCoverage*100).toFixed(1)}%`],['实像素 P10 对比度',`${result.report.minLowerDecileContrast.toFixed(1)}:1`],['当前引擎','端侧 ONNX 实跑 · 零云端上传'],['照片去重',`合并 ${result.report.deduplication.removed} 张重复照片`]
  ]} explanation="本机识别画面与人脸，通过几何护栏的候选由 Critic 排序。照片不上传。"/></div></>:<div className="v5-offline-empty">把 2–6 张喜欢的照片放进来<br/><small>照片不会上传，首次联网缓存模型后，可断网进行人脸检测与审美选优。</small></div>}
  {zoom&&result&&<div className="v5-zoom" role="dialog" aria-label="离线手账大图"><button onClick={()=>setZoom(false)}>关闭</button><img src={result.imageUrl} alt="离线手账大图"/></div>}
 </main>;
}
