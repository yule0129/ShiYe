import {readExifCaptureTime} from '../shared/plogLayout.mjs';
import {createPortal} from 'react-dom';
import {CraftSheet,SlidingSegmented} from './components/AppleCraftControls';
import { V4PlogPageCanvas as PlogPageCanvas } from './components/V4PlogPageCanvas';

import { AnimatePresence, LayoutGroup, motion, MotionConfig } from 'framer-motion';
import { MorphingPopover, DraggableAppleSheet, ExpandableGlassDock } from './components/AppleMorphingPrimitives';
import { ReactNode, useEffect, useRef, useState } from 'react';
import { Plus, Images, BookOpen, ChevronDown, Download, FlaskConical, PenLine, Play, Redo2, Scissors, Undo2, X } from 'lucide-react';
import { AlbumImportStage, Reconstruction, workspaceAction, workspaceButton } from './components/AlbumImportStage';
import { BookshelfView } from './components/BookshelfView';

import { JudgeViewModal } from './components/JudgeViewModal';
import { CanvasSnapshot, Perspective, PerspectivePlan } from './components/PlogPageCanvas';

import { INITIAL_PROJECTS, TEAM_MEMBERS } from './data/mock_activity';
import { readWorkspace, writeWorkspace } from './data/journalStorage';
import { FreehandStroke, MemberId, PhotoItem, RecordProject, StorylineOption } from './types/shiye';

const EMPTY_STROKES:FreehandStroke[]=[];
type Secondary = 'books' | 'export' | 'judge';
const tonal: Record<MemberId, PerspectivePlan['tone']> = {user_a:'warm',user_b:'playful',user_c:'quiet'};

function newProject(title: string, isShared: boolean): RecordProject {
  const id=crypto.randomUUID();
  return {id,title,dateLabel:new Date().toLocaleDateString('zh-CN'),isShared,members:[],
    userIntent:'',moodExpression:'',photos:[],stickers:[],evidences:[],versionLabel:'草稿',activeStorylineId:id,
    storylines:[{id,title,tag:'一起出去走走',angleDesc:'',layoutOrg:'multi_view',layoutLabel:'同行',
      moodTone:'',moodColor:'#5f7a6e',selectedPhotoIds:[],roleOverrides:{},generatedTitle:title,
      generatedSubtitle:'同一天，大家各自留了一些想再看的片刻。',photoCaptions:{},doodles:[]}]};
}

async function readPhoto(file: File, uploaderId: MemberId): Promise<PhotoItem> {
  const capturedAt=readExifCaptureTime(await file.arrayBuffer());
  return new Promise((resolve,reject)=>{
    if (!file.type.startsWith('image/') || file.size>18*1024*1024) {
      reject(new Error('请选择小于 18 MB 的图片。'));return;
    }
    const reader=new FileReader();
    reader.onerror=()=>reject(new Error(`无法读取 ${file.name}`));
    reader.onload=()=>resolve({capturedAt,id:crypto.randomUUID(),url:String(reader.result),
      title:file.name.replace(/\.[^.]+$/,''),uploaderId,aspect:'square',groupName:'',
      fileSavedTime:new Date().toLocaleString('zh-CN'),aiSummary:'',selectionReason:'',role:'context'});
    reader.readAsDataURL(file);
  });
}

function SecondaryDialog({title,close,children}:{title:string;close:()=>void;children:ReactNode}) {
  const surface=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const previous=document.activeElement as HTMLElement|null;
    const overflow=document.body.style.overflow;
    document.body.style.overflow='hidden';
    surface.current?.focus();
    const keyboard=(e:KeyboardEvent)=>{
      if(e.key==='Escape')close();
      if(e.key==='Tab'){
        const nodes=surface.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input, select, textarea, [tabindex="0"]');
        if(!nodes?.length)return;
        const first=nodes[0],last=nodes[nodes.length-1];
        if(e.shiftKey && (document.activeElement===first||document.activeElement===surface.current)){e.preventDefault();last.focus();}
        else if(!e.shiftKey && document.activeElement===last){e.preventDefault();first.focus();}
      }
    };
    window.addEventListener('keydown',keyboard);
    return ()=>{document.body.style.overflow=overflow;window.removeEventListener('keydown',keyboard);previous?.focus();};
  },[close]);
  return <motion.div initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}}
    onClick={e=>{if(e.target===e.currentTarget)close();}}
    className="fixed inset-0 z-50 flex items-end justify-center bg-black/25 backdrop-blur-sm sm:items-center sm:p-5">
    <div ref={surface} role="dialog" aria-modal="true" aria-labelledby="shiye-dialog-title" tabIndex={-1} className="w-full max-w-[850px] outline-none">
      <DraggableAppleSheet onClose={close} className="max-h-[90dvh] overflow-auto rounded-t-[30px] px-2 pb-2 pt-3 sm:rounded-[30px]">
        <div className="flex items-center justify-between px-6 pb-4">
          <h2 id="shiye-dialog-title" className="text-xl font-semibold tracking-tight">{title}</h2>
          <button type="button" className={workspaceButton} onClick={close} aria-label="关闭"><X size={17}/></button>
        </div>
        <div className="px-5 pb-5 sm:px-6">{children}</div>
      </DraggableAppleSheet>
    </div>
  </motion.div>;
}

export default function App() {
  const [blank]=useState(()=>newProject('今天的同行记',true));
  const [projects,setProjects]=useState<RecordProject[]>([blank,...INITIAL_PROJECTS]);
  const [restored,setRestored]=useState(false);
  const [projectId,setProjectId]=useState(blank.id);
  const [act,setAct]=useState<'import'|'journal'>('import');
  const [perspective,setPerspective]=useState<Perspective>('all');
  const [contributor,setContributor]=useState<MemberId>('user_a');
  const [result,setResult]=useState<{projectId:string;fingerprint:string;value:Reconstruction}>();
  const [anchors,setAnchors]=useState<Partial<Record<MemberId,string>>>({});
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [secondary,setSecondary]=useState<Secondary>();



  const uploadInput=useRef<HTMLInputElement>(null);

  const [privacyOn,setPrivacyOn]=useState(false);
  const [privacyMembers,setPrivacyMembers]=useState<string[]>(['user_a','user_b','user_c']);
  const [privacyPreview,setPrivacyPreview]=useState('');
  const [snapshot,setSnapshot]=useState<CanvasSnapshot|null>(null);
  const [ready,setReady]=useState<Perspective[]>([]);





  const [exporting,setExporting]=useState(false);
  const [includePrivate,setIncludePrivate]=useState(false);
  const running=useRef<AbortController>();
  const refreshAfterImport=useRef(false);
  const workspace=useRef<HTMLElement>(null);

  const project=projects.find(p=>p.id===projectId)!;
  const storyline=project.storylines.find(s=>s.id===project.activeStorylineId) ?? project.storylines[0];
  const fingerprint=project.photos.map(p=>p.id).join('/');
  useEffect(()=>{const selected=new Set(storyline.selectedPhotoIds);const photos=project.photos.filter(p=>!selected.size||selected.has(p.id)).slice(0,6).map(p=>p.url);window.dispatchEvent(new CustomEvent('shiye-workspace-photos',{detail:{photos,title:project.title}}));},[projectId,fingerprint,storyline.selectedPhotoIds.join('/'),project.title]);
  const reconstruction=result?.projectId===projectId && result.fingerprint===fingerprint ? result.value : undefined;
  const members=Object.values(TEAM_MEMBERS).filter(m=>project.members.includes(m.id) || anchors[m.id] || project.photos.some(p=>p.uploaderId===m.id));
  const kept=new Set(storyline.selectedPhotoIds);
  const plans:PerspectivePlan[]=members.flatMap(member=>{
    const credited=reconstruction?.people.detections.filter(d=>anchors[member.id] && d.trackId===anchors[member.id])
      .flatMap(d=>project.photos.filter(p=>p.id===d.photoId && p.uploaderId!==member.id && kept.has(p.id))) ?? [];
    const partner=(p:PhotoItem)=>reconstruction?.links.find(link=>link.kind==='bts' && [link.from,link.to].includes(p.id));
    const portrait=[...credited].sort((a,b)=>Number(!!partner(b))-Number(!!partner(a)))[0];
    const own=project.photos.find(p=>p.uploaderId===member.id && kept.has(p.id));
    const hero=portrait ?? own;
    return hero ? [{member:member.id,name:member.name,tone:tonal[member.id],heroPhoto:hero.id,portraitPhoto:portrait?.id}] : [];
  });

  useEffect(()=>{
    let active=true;
    readWorkspace().then(saved=>{
      if (!active || !saved || !saved.projects.some(p=>p.id===saved.projectId)) return;
      setProjects(saved.projects);
      setProjectId(saved.projectId);
    }).catch(()=>{}).finally(()=>{if(active)setRestored(true);});
    return ()=>{active=false;};
  },[]);
  useEffect(()=>{
    if (!restored) return;
    const save=setTimeout(()=>{void writeWorkspace({projects,projectId}).catch(()=>setNotice('本机存储已满，当前编辑仍可导出。'));},250);
    return ()=>clearTimeout(save);
  },[projects,projectId,restored]);

  useEffect(()=>{
    const frame=requestAnimationFrame(()=>window.scrollTo({top:0,behavior:'instant'}));
    return ()=>cancelAnimationFrame(frame);
  },[act,projectId]);
  useEffect(()=>{
    if (!notice) return;
    const timer=setTimeout(()=>setNotice(''),2500);
    return ()=>clearTimeout(timer);
  },[notice]);

  function updateProject(fn:(p:RecordProject)=>RecordProject) {
    setProjects(rows=>rows.map(p=>p.id===projectId?fn(p):p));
  }
  function updateStory(fn:(s:StorylineOption)=>StorylineOption) {
    updateProject(p=>({...p,storylines:p.storylines.map(s=>s.id===p.activeStorylineId?fn(s):s)}));
  }
  function cancelAnalysis() {
    running.current?.abort();
    running.current=undefined;
    setPending(false);
  }
  function openProject(id:string) {
    cancelAnalysis();
    setProjectId(id);
    setResult(undefined);setError('');setSecondary(undefined);setAnchors({});

    setPerspective('all');setAct('import');
  }
  function create(title:string,shared:boolean) {
    const next=newProject(title,shared);
    setProjects(rows=>[next,...rows]);
    openProject(next.id);
  }
  async function importFiles(files:File[],incremental=false) {
    cancelAnalysis();
    setError('');
    if (!files.length) return;
    const space=Math.max(0,20-project.photos.length);
    if (!space) {setError('当前手账最多容纳 20 张照片。');return;}
    setPending(true);
    const photos=await Promise.allSettled(files.slice(0,space).map(file=>readPhoto(file,contributor)));
    const added=photos.flatMap(p=>p.status==='fulfilled'?[p.value]:[]);
    setProjects(rows=>rows.map(p=>{
      if(p.id!==projectId)return p;
      const selected=added.slice(0,20-p.photos.length);
      return {...p,storylines:incremental?p.storylines.map(st=>st.id===p.activeStorylineId?{...st,selectedPhotoIds:[...st.selectedPhotoIds,...selected.map(ph=>ph.id)]}:st):p.storylines,photos:[...p.photos,...selected],members:[...new Set([...p.members,...selected.map(ph=>ph.uploaderId)])]};
    }));
    setPending(false);setResult(undefined);setAnchors({});if(incremental)refreshAfterImport.current=true;
    if (added.length<files.length) setError(`导入了 ${added.length} 张，未读入的图片可换一份再试。`);
  }
  async function analyze() {
    cancelAnalysis();
    setPending(true);setError('');
    const controller=new AbortController();
    running.current=controller;
    try {
      const res=await fetch('/api/reconstruct_album',{
        method:'POST',headers:{'Content-Type':'application/json'},signal:controller.signal,
        body:JSON.stringify({photos:project.photos.map(p=>({id:p.id,url:p.url,uploaderId:p.uploaderId,keep:p.isMustKeep}))}),
      });
      const data=await res.json();
      if (!res.ok) throw new Error(data.error || '还原现场失败');
      if (controller.signal.aborted) return;
      const output=data as Reconstruction;
      setResult({projectId,fingerprint,value:output});setAnchors({});
      const dropped=new Set(output.folds.map(p=>p.photoId));
      const order=output.groups.flatMap(group=>group.photoIds).filter(id=>!dropped.has(id));
      updateProject(p=>({...p,
        photos:p.photos.map(ph=>{
          const found=output.photos.find(item=>item.id===ph.id);
          return {...ph,aspect:found?.aspect ?? ph.aspect,faceBoxes:found?.faceBoxes,
            similarCandidateIds:output.folds.filter(item=>item.keeperId===ph.id).map(item=>item.photoId)};
        }),
        storylines:p.storylines.map(s=>s.id===p.activeStorylineId?{...s,selectedPhotoIds:order}:s),
      }));
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : '还原现场失败');
    } finally {
      if (running.current===controller) setPending(false);
    }
  }
  useEffect(()=>{if(refreshAfterImport.current){refreshAfterImport.current=false;void analyze();}},[fingerprint]);
  function restore(id:string) {
    if (!result) return;
    setResult({...result,value:{...result.value,folds:result.value.folds.filter(f=>f.photoId!==id)}});
    updateStory(s=>({...s,selectedPhotoIds:[...new Set([...s.selectedPhotoIds,id])]}));
  }
  function setAnchor(member:MemberId,track?:string) {
    setAnchors(prev=>{
      const next={...prev};
      for (const owner of Object.keys(next) as MemberId[]) if (next[owner]===track || owner===member) delete next[owner];
      if (track) next[member]=track;
      return next;
    });
  }
  function chooseView(view:Perspective) {
    if (!reconstruction) return;
    setPerspective(view);setAct('journal');

  }

  function reuseSample() {
    openProject(INITIAL_PROJECTS[0].id);
  }
  const privacyFaces=privacyOn?(reconstruction?.people.detections??[]).filter(d=>{
    const owner=Object.entries(anchors).find(([,track])=>track===d.trackId)?.[0];
    return storyline.selectedPhotoIds.includes(d.photoId) && (!snapshot || snapshot.photos.some(p=>p.id===d.photoId)) && (!owner || !privacyMembers.includes(owner));
  }).map(d=>({photoId:d.photoId,box:[d.box.x,d.box.y,d.box.w,d.box.h] as [number,number,number,number],trackId:d.trackId})):[];
  useEffect(()=>{
    if(secondary!=='export'||!privacyOn||!snapshot){setPrivacyPreview('');return;}
    let alive=true;const frame=requestAnimationFrame(()=>{void snapshot.renderPng().then(src=>{if(alive)setPrivacyPreview(src);}).catch(()=>{if(alive)setNotice('隐私预览暂未就绪，请稍后再试。');});});
    return ()=>{alive=false;cancelAnimationFrame(frame);};
  },[secondary,privacyOn,privacyMembers.join(','),snapshot]);
  const activePlan=plans.find(p=>p.member===perspective);
  const boardPhotos=snapshot?.photos ?? [];

  const privateIds=boardPhotos.filter(p=>p.isPrivate || p.shareScope==='team_only').map(p=>p.id);
  const names={books:'多日手账本',export:'导出手账',judge:'算法透视'};
  const [toolsOpen,setToolsOpen]=useState(false);
  const [navMount,setNavMount]=useState<HTMLElement|null>(null);
  useEffect(()=>{setNavMount(document.getElementById('v51-nav-slot'));const open=()=>setToolsOpen(true);window.addEventListener('shiye-open-tools',open);return()=>window.removeEventListener('shiye-open-tools',open);},[]);
  useEffect(()=>{const select=(event:Event)=>chooseView((event as CustomEvent<Perspective>).detail);window.addEventListener('shiye-choose-member',select);return()=>window.removeEventListener('shiye-choose-member',select);},[reconstruction,projectId,perspective]);
  useEffect(()=>{const show=()=>{if(snapshot)setSecondary('export');};window.addEventListener('shiye-privacy-export',show);return()=>window.removeEventListener('shiye-privacy-export',show);},[snapshot]);
  const navigation=<SlidingSegmented value={act} label="手账步骤" onChange={value=>{if(value==='import')setAct('import');else if(reconstruction)chooseView('all');else setAct('journal');}} options={[{value:'import',label:'还原现场'},{value:'journal',label:'拾页手账',disabled:!reconstruction&&act!=='journal'}]}/>;
  useEffect(()=>{const add=()=>uploadInput.current?.click();window.addEventListener('shiye-add-photos',add);return()=>window.removeEventListener('shiye-add-photos',add);},[]);
  return <MotionConfig reducedMotion="user"><div data-act={act} className="shiye-workspace min-h-screen bg-[var(--apple-bg)] pb-28 text-[var(--apple-ink)]">
    {navMount&&createPortal(<div className="v51-desktop-nav">{navigation}<button className={workspaceButton} onClick={()=>setToolsOpen(true)}>更多 <ChevronDown size={14}/></button></div>,navMount)}
    <CraftSheet open={toolsOpen} onClose={()=>setToolsOpen(false)} title="更多"><div className="v51-mobile-mode">{navigation}</div>
      <div className="v51-tool-grid">{([{id:'books',icon:BookOpen},{id:'judge',icon:FlaskConical}] as const).map(({id,icon:Icon})=><button key={id} onClick={()=>{setToolsOpen(false);setSecondary(id);}}><Icon size={20}/>{names[id]}</button>)}<button onClick={()=>{setToolsOpen(false);window.dispatchEvent(new Event('shiye-enter-offline'));}}>离线单机</button></div>
    </CraftSheet>

    <main ref={workspace} id="workspace" className="scroll-mt-36">
      {act==='import' ? <AlbumImportStage project={project} contributor={contributor} setContributor={setContributor} result={reconstruction}
        error={error} pending={pending} anchors={anchors} setAnchor={setAnchor} onFiles={files=>void importFiles(files)}
        onSample={reuseSample} onAnalyze={()=>void analyze()} onOpen={()=>chooseView('all')}
        onSelectForJournal={id=>updateStory(s=>({...s,selectedPhotoIds:s.selectedPhotoIds.includes(id)?s.selectedPhotoIds.filter(x=>x!==id):[...s.selectedPhotoIds,id]}))}
        onSetHeroPhoto={id=>updateStory(s=>({...s,roleOverrides:{...Object.fromEntries(Object.entries(s.roleOverrides).filter(([,role])=>role!=='hero')),[id]:'hero'}}))}
        onToggleMustKeep={id=>{cancelAnalysis();setResult(undefined);updateProject(p=>({...p,photos:p.photos.map(photo=>photo.id===id?{...photo,isMustKeep:!photo.isMustKeep}:photo)}));}}
        
        onToggleKept={restore} onRemove={id=>{cancelAnalysis();setResult(undefined);setAnchors({});updateProject(p=>({...p,photos:p.photos.filter(ph=>ph.id!==id)}));}}/>
      : <div className="mx-auto max-w-[760px] px-4 pt-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#d5cfc1] pb-3">
          <h1 className="text-2xl font-semibold tracking-tight">{project.title}</h1>

        </div>
        <PlogPageCanvas key={project.id} project={project} storyline={storyline} perspective={perspective} plans={plans}
          onOpenBrushCutout={()=>{}} onReady={setReady} onSnapshot={setSnapshot} onPhotoPick={()=>{}}
          spaciousMode={false} onUpdatePrompt={value=>updateStory(s=>({...s,plogPrompt:value}))} onUpdateDensity={value=>updateStory(s=>({...s,plogDensity:value}))} privacyFaces={privacyFaces} penActive={false} penColor="#684731" strokes={EMPTY_STROKES}
          onAddStroke={()=>{}}
          onToggleLockPhoto={id=>updateProject(p=>({...p,photos:p.photos.map(ph=>ph.id===id?{...ph,isLocked:!ph.isLocked}:ph)}))}
          onChangePhotoRole={(id,role)=>{setPerspective('all');updateStory(s=>({...s,roleOverrides:{
            ...Object.fromEntries(Object.entries(s.roleOverrides).filter(([,value])=>value!=='hero')),[id]:role,
          }}));}}
          onSwapCandidatePhoto={(old,id)=>updateStory(s=>({...s,selectedPhotoIds:[...new Set(s.selectedPhotoIds.map(x=>x===old?id:x))],roleOverrides:{...Object.fromEntries(Object.entries(s.roleOverrides).filter(([key])=>key!==old)),...(s.roleOverrides[old]?{[id]:s.roleOverrides[old]}:{})}}))}
          
          onUpdateText={(field,value)=>updateStory(s=>field==='title'?{...s,generatedTitle:value,plogTextOverrides:{...s.plogTextOverrides,[field]:value}}:field==='subtitle'?{...s,generatedSubtitle:value}
            :{...s,photoCaptions:{...s.photoCaptions,[field]:value},plogTextOverrides:{...s.plogTextOverrides,[field]:value}})}
          onUpdateStickerPos={(id,x,y)=>updateProject(p=>({...p,stickers:p.stickers.map(row=>row.id===id?{...row,x,y}:row)}))}
          onUpdateStickerProps={(id,patch)=>updateProject(p=>({...p,stickers:p.stickers.map(row=>row.id===id?{...row,...patch}:row)}))}
          onDeleteSticker={id=>updateProject(p=>({...p,stickers:p.stickers.filter(row=>row.id!==id)}))}
          onUpdateDoodlePos={(id,x,y)=>updateStory(s=>({...s,doodles:s.doodles.map(row=>row.id===id?{...row,x,y}:row)}))}
          onDeleteDoodle={id=>updateStory(s=>({...s,doodles:s.doodles.filter(row=>row.id!==id)}))}
          onNotify={setNotice}/>
      </div>}
    </main>

    <input ref={uploadInput} type="file" accept="image/*" multiple className="sr-only" aria-label="选择补充照片" onChange={e=>{void importFiles(Array.from(e.target.files??[]),act==='journal');e.target.value='';}}/>
    <AnimatePresence>{secondary && <SecondaryDialog title={names[secondary]} close={()=>setSecondary(undefined)}>
      {secondary==='judge' && <JudgeViewModal relations={snapshot?.relations}/>}
      {secondary==='books' && <BookshelfView projects={projects} onSelectProject={openProject} onCreateNewProject={create}/>}
      {secondary==='export' && snapshot && <div className="grid justify-items-start gap-3 text-sm">
        <label className="inline-flex items-center gap-2"><input type="checkbox" aria-label="手绘贴纸遮脸" checked={privacyOn} onChange={e=>{setPrivacyOn(e.target.checked);if(e.target.checked)setPrivacyMembers(perspective==='all'?members.map(m=>m.id):[perspective]);}}/>用风格手绘贴纸遮挡未选成员人脸</label>
        {privacyOn && <><div role="group" aria-label="保留露脸的成员" className="flex flex-wrap gap-2">{members.map(m=><button type="button" key={m.id} className={workspaceButton} aria-pressed={privacyMembers.includes(m.id)} onClick={()=>setPrivacyMembers(v=>v.includes(m.id)?v.filter(id=>id!==m.id):[...v,m.id])}>{m.name}</button>)}</div><p className="text-xs text-stone-600">已遮挡 {privacyFaces.length} 处检测人脸。尚未确认身份的人脸也会遮挡。</p>{privacyPreview && <img data-privacy-export-preview src={privacyPreview} alt="隐私贴纸导出预览" className="max-h-[48vh] rounded-xl object-contain"/>}</>}

        {!!privateIds.length && <label className="inline-flex items-center gap-2"><input type="checkbox" checked={includePrivate} onChange={e=>setIncludePrivate(e.target.checked)}/>包含仅队友可见的照片</label>}
        <button type="button" className={workspaceAction} disabled={exporting}
          onClick={async()=>{
            setExporting(true);
            try {await snapshot.exportPng(includePrivate?[]:privateIds);setSecondary(undefined);}
            catch {setNotice('当前画布未能导出，请稍后重试。');}
            finally{setExporting(false);}
          }}><Download size={16}/>{exporting?'合成中…':'下载当前画布 PNG'}</button>
      </div>}
    </SecondaryDialog>}</AnimatePresence>
    {notice && <div role="status" className="fixed bottom-4 left-1/2 z-50 max-w-[90vw] -translate-x-1/2 rounded-md bg-[#28241c] px-4 py-2 text-sm text-[#fffaf0] shadow">{notice}</div>}
  </div></MotionConfig>;
}
