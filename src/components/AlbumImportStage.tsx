import { AppleAlbumCarousel } from './AppleAlbumCarouselModal';
import { useId, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Camera, ChevronRight, Images, Layers, Upload } from 'lucide-react';
import { TEAM_MEMBERS } from '../data/mock_activity';
import { BoundingBox, MemberId, PhotoItem, RecordProject } from '../types/shiye';

export interface Reconstruction {
  groups: Array<{id: string; photoIds: string[]}>;
  folds: Array<{photoId: string; keeperId: string}>;
  links: Array<{from: string; to: string; kind: 'closeup' | 'bts' | 'reverse'; affinity: number; confidence: number}>;
  people: {
    detections: Array<{boxId: string; photoId: string; trackId: string; box: BoundingBox}>;
    matches: Array<{from: string; to: string; confidence: number}>;
  };
  photos: Array<{id: string; aspect: PhotoItem['aspect']; faceBoxes: BoundingBox[]}>;
  inferenceMs: number;
}

const captions = { bts: '幕后花絮', closeup: '远景与细节', reverse: '正反视角' };
export const workspaceButton = 'apple-press relative inline-flex min-h-11 items-center justify-center gap-2 rounded-full border border-transparent px-4 py-2 text-sm font-medium text-[#1C1917] hover:bg-black/[.045] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5F7A6E] disabled:opacity-40';
export const workspaceAction = `${workspaceButton} bg-[#1C1917] text-white shadow-sm hover:bg-[#36332f]`;


interface Props {
  project: RecordProject;
  contributor: MemberId;
  setContributor: (id: MemberId) => void;
  result?: Reconstruction;
  pending: boolean;
  error: string;
  anchors: Partial<Record<MemberId, string>>;
  setAnchor: (member: MemberId, track?: string) => void;
  onFiles: (files: File[]) => void;
  onSample: () => void;
  onAnalyze: () => void;
  onOpen: () => void;
  onToggleKept: (id: string) => void;
  onSelectForJournal: (id: string) => void;
  onSetHeroPhoto: (id: string) => void;
  onToggleMustKeep: (id: string) => void;
  onOpenBrushCutout?: (photo: PhotoItem) => void;
  onRemove: (id: string) => void;
}

export function AlbumImportStage({
  project, contributor, setContributor, result, pending, error, anchors, setAnchor, onFiles, onSample, onAnalyze,
  onOpen, onToggleKept, onSelectForJournal, onSetHeroPhoto, onToggleMustKeep, onOpenBrushCutout, onRemove,
}: Props) {
  const fileInput = useId();
  const [viewMode,setViewMode]=useState<'magnet'|'album'>('magnet');
  const reduce = useReducedMotion();
  const groups = result?.groups ?? Object.keys(TEAM_MEMBERS).map(id => ({
    id, photoIds: project.photos.filter(p => p.uploaderId === id).map(p => p.id),
  })).filter(x => x.photoIds.length);
  const folded = new Set(result?.folds.map(fold => fold.photoId));
  const positions = new Map<string, { x: number; y: number }>();
  let row = 0;
  for (const group of groups) {
    const visible = group.photoIds.filter(id => !folded.has(id));
    visible.forEach((id, i) => positions.set(id, { x: 20+(i%4)*155, y: 18+(row+Math.floor(i/4))*132 }));
    row += Math.ceil(visible.length/4);
  }
  const height = Math.max(row*132, 170);
  const connections = (result?.links ?? []).filter(link => positions.has(link.from) && positions.has(link.to))
    .sort((a,b) => Number(b.kind === 'bts')-Number(a.kind === 'bts')).slice(0,6);

  return <section className="mx-auto grid max-w-6xl gap-x-12 gap-y-7 px-4 pb-14 pt-10 md:grid-cols-[minmax(220px,290px)_minmax(0,1fr)] md:px-8 md:pt-14">
    <div>
      <h1 className="text-[38px] font-semibold leading-[1.15] tracking-[-.045em] text-[#241f17]">把照片放在一起</h1>
      <p className="mt-3 text-sm leading-6 text-[#5d574b]">按拍摄者导入。还原后可以查看合并的片段、重复照片和不同角度的故事。</p>
      <label className="mb-2 mt-7 block text-xs font-semibold" htmlFor={fileInput+'-member'}>拍摄者</label>
      <select id={fileInput+'-member'} value={contributor}
        onChange={e => setContributor(e.target.value as MemberId)}
        className="mb-3 w-full rounded-2xl border border-black/[.06] bg-white/70 px-4 py-3 text-sm text-[#332c24]">
        {Object.values(TEAM_MEMBERS).map(member => <option key={member.id} value={member.id}>{member.name}</option>)}
      </select>
      <div className="flex flex-wrap gap-2">
        <input id={fileInput} type="file" accept="image/*" multiple className="peer sr-only"
          onChange={e => { onFiles(Array.from(e.currentTarget.files ?? [])); e.currentTarget.value=''; }} />
        <label htmlFor={fileInput} className={`${workspaceButton} cursor-pointer peer-focus-visible:outline peer-focus-visible:outline-2`}><Upload size={16} />选照片</label>
        <button className={workspaceButton} type="button" onClick={onSample}><Images size={16} />用示例试试</button>
      </div>
      <div className="mt-6 border-t border-[#d5cfc1] pt-5">
        {result
          ? <button type="button" className={workspaceAction} onClick={onOpen}>编进手账 <ChevronRight size={17} /></button>
          : <button type="button" className={workspaceAction} disabled={pending || project.photos.length<3} onClick={onAnalyze}>
              <Layers size={16} />{pending ? '正在还原现场…' : '还原现场'}
            </button>}
        <p className="mt-2 text-xs leading-5 text-[#5d574b]" role="status">
          {error || (result ? `${result.groups.length} 个片段 · 折叠 ${result.folds.length} 张` : '选 3–20 张照片开始。')}
        </p>
      </div>
      {!!result?.people.detections.length && <details className="mt-5 border-t border-[#d5cfc1] pt-4">
        <summary className="cursor-pointer text-sm font-medium">确认照片里的人</summary>
        <p className="my-2 text-xs leading-5 text-[#5d574b]">用拍摄者下拉框选成员，再点确认的头像。切换主角时会优先采用朋友拍到的照片。</p>
        <div className="flex flex-wrap gap-2">
          {result.people.detections.map(d => {
            const photo=project.photos.find(p => d.photoId===p.id);
            if (!photo) return null;
            const assigned=Object.entries(anchors).find(([,id])=>id===d.trackId)?.[0] as MemberId | undefined;
            const b=d.box;
            return <button type="button" key={d.boxId} className="overflow-hidden rounded-md border border-[#bdb4a2] bg-[#fffcf3]"
              aria-label={`确认 ${photo.title} 中的人物 ${d.boxId}`} aria-pressed={assigned===contributor}
              onClick={() => setAnchor(contributor,assigned===contributor ? undefined : d.trackId)}>
              <svg width="52" height="49" viewBox={`${b.x} ${b.y} ${b.w} ${b.h}`} preserveAspectRatio="xMidYMid slice" aria-hidden>
                <image href={photo.url} width="1" height="1" preserveAspectRatio="none" />
              </svg>
              {assigned && <span className="block px-1 text-[10px]">{TEAM_MEMBERS[assigned].name}</span>}
            </button>;
          })}
        </div>
      </details>}
    </div>
    <div className="min-w-0">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs font-medium text-[#5d574b]">
        <span>{result ? '还原现场' : '待归拢的照片'}</span>
        <span>{project.photos.length} 张照片</span>
      </div>
      {positions.size>0 && <div className="apple-segmented-track mb-5 inline-flex rounded-full p-1">
        {(['magnet','album'] as const).map(mode=><button key={mode} type="button" className={`${workspaceButton} ${viewMode===mode?'apple-segmented-thumb':''}`}
          aria-pressed={viewMode===mode} onClick={()=>setViewMode(mode)}>{mode==='magnet'?'磁吸现场':'滑动相册'}</button>)}
      </div>}
      {viewMode==='album' && positions.size>0 ? <AppleAlbumCarousel photos={project.photos} storyline={project.storylines.find(s=>s.id===project.activeStorylineId)!}
        onSelectForJournal={onSelectForJournal} onSetHeroPhoto={onSetHeroPhoto}
        onOpenBrushCutout={onOpenBrushCutout} onToggleMustKeep={onToggleMustKeep}/>
      : positions.size===0 ? <label htmlFor={fileInput}
        onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();onFiles(Array.from(e.dataTransfer.files));}}
        className="flex min-h-[360px] cursor-pointer flex-col items-center justify-center gap-4 rounded-[32px] border border-black/[.04] bg-white/60 text-sm text-[#78716C] shadow-[0_16px_60px_-30px_rgba(28,25,23,.12)]">
        <Camera size={26} strokeWidth={1.5} aria-hidden />把照片拖进这里
      </label> : <>
        <div data-testid="album-magnet" className="relative overflow-hidden rounded-[28px] border border-black/[.04] bg-white/50 shadow-[0_14px_50px_-30px_rgba(28,25,23,.18)]"
          style={{aspectRatio:`640 / ${height}`}} onDragOver={e=>e.preventDefault()}
          onDrop={e=>{e.preventDefault();onFiles(Array.from(e.dataTransfer.files));}}>
          <svg viewBox={`0 0 640 ${height}`} className="absolute inset-0 h-full w-full" aria-label="跨视角关系线">
            {connections.map(link => {
              const a=positions.get(link.from)!,b=positions.get(link.to)!;
              const x=a.x+64,y=a.y+44,u=b.x+64,v=b.y+44;
              return <motion.path key={link.from+link.to} d={`M ${x} ${y} C ${x} ${y+38}, ${u} ${v-38}, ${u} ${v}`}
                pathLength={1} strokeDasharray={1} initial={{strokeDashoffset:reduce?0:1}} animate={{strokeDashoffset:0}} transition={{duration:reduce?0:.28,delay:reduce?0:.18}}
                stroke={link.kind==='bts'?'#a5543a':'#687f72'} strokeWidth={4} fill="none" aria-label={captions[link.kind]} />;
            })}
          </svg>
          {project.photos.map(photo => {
            const at=positions.get(photo.id);
            if (!at) return null;
            const member=TEAM_MEMBERS[photo.uploaderId];
            const dropped=result?.folds.filter(row=>row.keeperId===photo.id).length ?? 0;
            return <motion.figure key={photo.id} initial={false}
              animate={{ left:`${at.x/6.4}%`, top:`${100*at.y/height}%`, rotate: result ? 0 : ({user_a:-3,user_b:2,user_c:-1}[photo.uploaderId]) }}
              transition={reduce ? {duration:0} : {type:'spring',stiffness:350,damping:28}}
              className="absolute w-[21.5%] overflow-hidden rounded-md bg-white shadow-sm">
              <img src={photo.url} alt={photo.title} className="aspect-[1.55] w-full object-cover" style={{borderTop:`4px solid ${member.avatarColor}`}} />
              <figcaption className="flex min-h-5 items-center justify-between gap-1 px-1.5 text-[10px] sm:min-h-6 sm:text-xs">
                <span className="truncate">{member.name}</span>
                {dropped>0 && <span aria-label={`折叠 ${dropped} 张照片`}>+{dropped}</span>}
                {!result && <button aria-label={`移除 ${photo.title}`} className="px-1 leading-4" onClick={()=>onRemove(photo.id)}>×</button>}
              </figcaption>
            </motion.figure>;
          })}
        </div>
        {!!result?.folds.length && <details className="mt-2 text-xs text-[#5d574b]">
          <summary className="cursor-pointer py-1">查看折叠的照片</summary>
          {result.folds.map(fold => <div key={fold.photoId} className="mt-2 flex items-center justify-between gap-2">
            <span>{project.photos.find(p=>p.id===fold.photoId)?.title}</span>
            <button type="button" className={workspaceButton} onClick={()=>onToggleKept(fold.photoId)}>也留在手账</button>
          </div>)}
        </details>}
        {connections.length>0 && <ul className="mt-3 grid gap-1 text-xs leading-5 text-[#5d574b]">
          {connections.map(link => <li key={link.from+link.to}><strong>{captions[link.kind]}</strong> · {project.photos.find(p=>p.id===link.from)?.title} ↔ {project.photos.find(p=>p.id===link.to)?.title}</li>)}
        </ul>}
      </>}
    </div>
  </section>;
}
