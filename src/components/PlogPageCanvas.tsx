import React, { useEffect, useRef, useState } from 'react';
import { animate, AnimatePresence, motion } from 'framer-motion';
import { ArrowLeftRight, Droplets, Pin, RotateCw, Scissors, Trash2, ZoomIn, ZoomOut } from 'lucide-react';
import { CanvasDoodle, FreehandStroke, MemberId, PhotoItem, PhotoRole, RecordProject, StorylineOption } from '../types/shiye';
import { TEAM_MEMBERS } from '../data/mock_activity';
import {
  DenseScrapbookPlogStage, PlogBox, PlogCandidate, PlogResponse, PlogScorePanel, PlogStyle, plogStyles,
} from './DenseScrapbookPlogStage';

export type Perspective = 'all' | MemberId;
export interface PerspectivePlan {
  member: MemberId;
  name: string;
  tone: 'warm' | 'playful' | 'quiet';
  heroPhoto: string;
  portraitPhoto?: string;
}
export interface CanvasSnapshot {
  title: string;
  photos: PhotoItem[];
  exportPng: (excluded?: string[]) => Promise<void>;
  renderPng: () => Promise<string>;
  width: number;
  height: number;
  stops: PlogBox[];
  relations?: Array<{kind?:string;confidence:number;fromId:string;toId:string}>;
}
export interface PlogPageCanvasProps {
  project: RecordProject;
  storyline: StorylineOption;
  spaciousMode: boolean;
  onUpdatePrompt: (value:string)=>void;
  onUpdateDensity: (value:'airy'|'balanced'|'rich')=>void;
  privacyFaces?: Array<{photoId:string;box:PlogBox;trackId?:string}>;
  penActive: boolean;
  penColor: string;
  strokes: FreehandStroke[];
  onAddStroke: (stroke: FreehandStroke) => void;
  onToggleLockPhoto: (photoId: string) => void;
  onChangePhotoRole: (photoId: string, role: PhotoRole) => void;
  onSwapCandidatePhoto: (photoId: string, candidateId: string) => void;
  onOpenBrushCutout: (photo: PhotoItem) => void;
  onUpdateText: (field: string, value: string) => void;
  onUpdateStickerPos: (stickerId: string, x: number, y: number) => void;
  onUpdateDoodlePos?: (doodleId: string, x: number, y: number) => void;
  onUpdateStickerProps: (
    stickerId: string,
    patch: Partial<{ scale: number; rotation: number; hasBorder: boolean; isLocked: boolean }>
  ) => void;
  onDeleteSticker: (stickerId: string) => void;
  onDeleteDoodle: (doodleId: string) => void;
  onNotify: (msg: string) => void;
  perspective: Perspective;
  plans: PerspectivePlan[];
  onReady: (views: Perspective[]) => void;
  onSnapshot: (snapshot: CanvasSnapshot | null) => void;
  onPhotoPick: (photo: PhotoItem) => void;
  gachaSeed?: number;
  hasAddedBtsSticker?: boolean;
  hasGrownCandidNode?: boolean;
  onAddBtsSticker?: () => void;
  onGrowCandidNode?: () => void;
}

const button = 'apple-press inline-flex min-h-10 items-center justify-center gap-1.5 rounded-full border border-black/[.05] bg-white/50 px-4 py-2 text-xs font-medium text-stone-800 hover:bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-700 disabled:opacity-50';
const styles = Object.keys(plogStyles) as PlogStyle[];

function overlaps(a: PlogBox, b: PlogBox) {
  return a[0] < b[0]+b[2] && a[0]+a[2] > b[0] && a[1] < b[1]+b[3] && a[1]+a[3] > b[1];
}

function closestSafe(layout: PlogCandidate, x: number, y: number, size: number, turn: number) {
  const angle = turn*Math.PI/180;
  const radius = size*(Math.abs(Math.cos(angle))+Math.abs(Math.sin(angle)))/2+4;
  const valid = (px: number, py: number) => {
    const a: PlogBox = [px-radius, py-radius, 2*radius, 2*radius];
    return px >= radius && px <= layout.width-radius && py >= radius && py <= layout.height-radius
      && !layout.protectedBoxes.some(b => overlaps(a, b)) && !layout.texts.some(t => overlaps(a, t.box));
  };
  const px = x*layout.width/100, py = y*layout.height/100;
  if (valid(px, py)) return { x, y };
  let best: { x: number; y: number; distance: number } | null = null;
  for (let sy = Math.ceil(radius); sy <= layout.height-radius; sy += 10) {
    for (let sx = Math.ceil(radius); sx <= layout.width-radius; sx += 10) {
      const distance = (sx-px)**2+(sy-py)**2;
      if ((!best || distance < best.distance) && valid(sx, sy))
        best = { x: sx/layout.width*100, y: sy/layout.height*100, distance };
    }
  }
  return best;
}

async function rasterizeExportText(original: SVGSVGElement, clone: SVGSVGElement) {
  // SVG loaded as an Image may silently substitute embedded CJK web fonts.
  // Rasterize the live, font-loaded glyphs at 3x; photo geometry stays vector.
  await document.fonts.ready;
  const live=[...original.querySelectorAll<SVGTextElement>('text')];
  const copies=[...clone.querySelectorAll<SVGTextElement>('text')];
  for(let i=0;i<live.length;i++) {
    const source=live[i],target=copies[i],box=source.getBBox();
    if(!box.width || !box.height || !target)continue;
    const pad=3,scale=3,canvas=document.createElement('canvas');
    canvas.width=Math.ceil((box.width+pad*2)*scale);canvas.height=Math.ceil((box.height+pad*2)*scale);
    const context=canvas.getContext('2d')!;context.scale(scale,scale);context.translate(pad-box.x,pad-box.y);
    const lines=source.querySelectorAll<SVGTSpanElement>('tspan');
    for(const line of lines.length?[...lines]:[source]) {
      const style=getComputedStyle(line);context.font=`${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
      context.fillStyle=style.fill;context.textBaseline='alphabetic';
      context.textAlign=style.textAnchor==='middle'?'center':style.textAnchor==='end'?'right':'left';
      let x=Number(line.getAttribute('x')??source.getAttribute('x')??0),y=Number(line.getAttribute('y')??source.getAttribute('y')??0);
      if(!lines.length && ['central','middle'].includes(style.dominantBaseline)) {
        const metrics=context.measureText(line.textContent??'');
        y=box.y+metrics.actualBoundingBoxAscent;
      }
      context.fillText(line.textContent??'',x,y);
    }
    const image=document.createElementNS('http://www.w3.org/2000/svg','image');
    image.setAttribute('x',String(box.x-pad));image.setAttribute('y',String(box.y-pad));
    image.setAttribute('width',String(canvas.width/scale));image.setAttribute('height',String(canvas.height/scale));
    image.setAttribute('href',canvas.toDataURL('image/png'));
    if(target.hasAttribute('transform'))image.setAttribute('transform',target.getAttribute('transform')!);
    target.replaceWith(image);
  }
}

async function renderCanvas(board: HTMLDivElement | null, layout: PlogCandidate, excluded: string[] = []) {
  const original=board?.querySelector('svg[data-layout-id]');
  if (!original || !board) throw new Error('当前排版尚未加载');
  const svg=original.cloneNode(true) as SVGSVGElement;
  await rasterizeExportText(original as SVGSVGElement,svg);
  const xmlns='http://www.w3.org/2000/svg';
  const filtered=new Set(excluded);
  for (const element of svg.querySelectorAll('[data-photo-id],[data-note-id],[data-link-photos]')) {
    const keys=[element.getAttribute('data-photo-id'),element.getAttribute('data-note-id'),
      ...(element.getAttribute('data-link-photos') ?? '').split(' ')];
    if (keys.some(id=>id && filtered.has(id))) element.remove();
  }
  svg.setAttribute('xmlns',xmlns);
  svg.setAttribute('width',String(layout.width));
  svg.setAttribute('height',String(layout.height));
  for (const layer of board.querySelectorAll<HTMLElement>('[data-export-layer]')) {
    if (layer.dataset.sourcePhoto && filtered.has(layer.dataset.sourcePhoto)) continue;
    const position=(v: string, size: number) => parseFloat(v)*size/100;
    const x=position(layer.style.left,layout.width),y=position(layer.style.top,layout.height);
    const size=position(layer.style.width,layout.width);
    const rotate=layer.style.transform.match(/rotate\(([^d]+)deg\)/)?.[1] ?? '0';
    const group=document.createElementNS(xmlns,'g');
    group.setAttribute('transform',`translate(${x} ${y}) rotate(${rotate})`);
    const sticker=layer.querySelector('img');
    const element=sticker ? document.createElementNS(xmlns,'image') : layer.querySelector('svg')?.cloneNode(true) as SVGElement | undefined;
    if (!element) continue;
    if (sticker) element.setAttribute('href',sticker.src);
    for (const [name,value] of Object.entries({x:-size/2,y:-size/2,width:size,height:size})) element.setAttribute(name,String(value));
    group.append(element);
    svg.append(group);
  }
  const pen=board.querySelector('[data-export-pen]')?.cloneNode(true) as SVGElement | undefined;
  if (pen) {
    pen.setAttribute('width',String(layout.width));
    pen.setAttribute('height',String(layout.height));
    svg.append(pen);
  }
  await Promise.all([...svg.querySelectorAll('image')].map(async item => {
    const href=item.getAttribute('href')!;
    if (href.startsWith('data:')) return;
    const response=await fetch(href);
    if (!response.ok) throw new Error('有照片未加载完成');
    const blob=await response.blob();
    const data=await new Promise<string>((resolve,reject) => {
      const reader=new FileReader();
      reader.onload=()=>resolve(String(reader.result));
      reader.onerror=()=>reject(new Error('无法读取照片'));
      reader.readAsDataURL(blob);
    });
    item.setAttribute('href',data);
  }));
  const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml;charset=utf-8'}));
  try {
    const src=new Image();
    src.src=url;
    await src.decode();
    const canvas=document.createElement('canvas');
    canvas.width=layout.width;
    canvas.height=layout.height;
    canvas.getContext('2d')!.drawImage(src,0,0);
    return canvas.toDataURL('image/png');
  } finally { URL.revokeObjectURL(url); }
}

function Doodle({ item }: { item: CanvasDoodle }) {
  const shapes: Record<CanvasDoodle['type'], string> = {
    curved_arrow: 'M5 39Q26 12 51 21M42 13L52 21L41 30',
    brush_icon: 'M13 39L37 15M34 11L42 19M7 45Q17 43 20 34',
    stamp_done: 'M29 4a24 24 0 1 0 .1 0M17 29l9 8 16-18',
    rain_drop: 'M15 12l-6 16m19-11-6 16m19-20-6 16',
    sparkle: 'M29 5Q31 27 53 29Q31 31 29 53Q27 31 5 29Q27 27 29 5Z',
    custom_figure: 'M29 5a9 9 0 1 0 .1 0M12 51q0-22 17-22t17 22',
  };
  return <svg viewBox="0 0 58 58" className="h-full w-full" aria-label={item.label}>
    <path d={shapes[item.type]} fill="none" stroke={item.color} strokeWidth={2.3} strokeLinecap="round" strokeLinejoin="round" />
  </svg>;
}

export function PlogPageCanvas({
  project, storyline, spaciousMode, onUpdatePrompt, onUpdateDensity, privacyFaces=[], penActive, penColor, strokes, onAddStroke, onToggleLockPhoto,
  onChangePhotoRole, onSwapCandidatePhoto, onOpenBrushCutout, onUpdateText,
  onUpdateStickerPos, onUpdateDoodlePos, onUpdateStickerProps, onDeleteSticker, onDeleteDoodle, onNotify,
  perspective, plans, onReady, onSnapshot, onPhotoPick, gachaSeed = 0, hasAddedBtsSticker, hasGrownCandidNode, onAddBtsSticker, onGrowCandidNode,
}: PlogPageCanvasProps) {
  const [promptDraft,setPromptDraft]=useState(storyline.plogPrompt??'');
  useEffect(()=>setPromptDraft(storyline.plogPrompt??''),[storyline.id,storyline.plogPrompt]);
  const [selectedStyle, setSelectedStyle] = useState<PlogStyle | null>(null);
  const [toneHarmonize,setToneHarmonize]=useState(false);
  const [cutoutOverrides,setCutoutOverrides]=useState<Record<string,boolean>>({});
  const [variant, setVariant] = useState<string>();
  const [previews, setPreviews] = useState<{key: string; layouts: Partial<Record<Perspective, PlogResponse>>}>();
  const [settledRequest, setSettledRequest] = useState('');
  const requestedView = useRef(perspective);
  requestedView.current = perspective;
  const [failure, setFailure] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [page, setPage] = useState(0);
  const [selection, setSelection] = useState<string | null>(null);
  const [layerSelection, setLayerSelection] = useState<string | null>(null);
  useEffect(()=>{const dismiss=(event:KeyboardEvent)=>{if(event.key==='Escape')setSelection(null);};window.addEventListener('keydown',dismiss);return()=>window.removeEventListener('keydown',dismiss);},[]);
  const [editing, setEditing] = useState<{ field: string; value: string;box?:PlogBox } | null>(null);
  const [stroke, setStroke] = useState<FreehandStroke | null>(null);
  const board = useRef<HTMLDivElement>(null);
  const cancelDrag = useRef<() => void>();
  const settle = useRef<{ stop: () => void }>();
  const drawing = useRef<FreehandStroke | null>(null);
  const previousGacha = useRef(gachaSeed);

  const chosen = [...new Set(storyline.selectedPhotoIds)]
    .map(id => project.photos.find(p => p.id === id))
    .filter((p): p is PhotoItem => Boolean(p));
  const groupCount = Math.max(1, Math.ceil(chosen.length/9));
  const pageIndex = Math.min(page, groupCount-1);
  const size = Math.ceil(chosen.length/groupCount);
  const photos = chosen.slice(pageIndex*size, (pageIndex+1)*size);
  const preferredId = photos.find(p => storyline.roleOverrides[p.id] === 'hero')?.id;
  const canGenerate = photos.length >= 3;
  const entries = photos.map(item => item.id);
  const requests = JSON.stringify(Object.fromEntries([
    ...(['all', ...plans.map(p => p.member)] as Perspective[]).map(view => {
      const plan = plans.find(row => row.member === view);
      const hero = plan?.heroPhoto ?? preferredId;
      const members = plan && !entries.includes(plan.heroPhoto)
        ? [...photos.slice(0,-1), project.photos.find(p => p.id===plan.heroPhoto)!] : photos;
      return [view, {
        title: storyline.generatedTitle, subtitle: storyline.generatedSubtitle, userIntent:storyline.plogPrompt??'', density:storyline.plogDensity??'balanced',cutoutOverrides, copyOverrides: storyline.plogTextOverrides ?? {},
        perspective: plan,
        photos: members.filter(Boolean).map(photo => {
          const member = TEAM_MEMBERS[photo.uploaderId];
          return {
            id: photo.id, url: photo.url, uploaderId: photo.uploaderId, memberName: member?.name,
            memberColor: member?.avatarColor, caption: storyline.photoCaptions[photo.id] ?? photo.memberNote ?? '',
            eventDate:photo.eventDate, preferred: photo.id === hero,
          };
        }),
      }];
    }),
  ]));

  useEffect(() => {
    if (!canGenerate) return;
    const abort = new AbortController();
    async function warm() {
      const bodies = JSON.parse(requests) as Partial<Record<Perspective, unknown>>;
      const pending = Object.keys(bodies) as Perspective[];
      const layouts: Partial<Record<Perspective, PlogResponse>> = {};
      setFailure('');
      while (pending.length && !abort.signal.aborted) {
        const wanted = pending.indexOf(requestedView.current);
        const view = pending.splice(Math.max(0,wanted),1)[0];
        try {
          const res = await fetch('/api/generate_plog_candidates', {
            method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(bodies[view]), signal:abort.signal,
          });
          const data = await res.json();
          if (!res.ok || !data.criticLoaded || !data.candidates?.length) throw new Error(data.error || '这组照片暂无可用版式。');
          if (abort.signal.aborted) return;
          if(view===requestedView.current && Object.entries(cutoutOverrides).some(([id,wanted])=>wanted && !data.styleCandidates.some((candidate:PlogCandidate)=>candidate.photos.some(frame=>frame.id===id && !!frame.cutoutUrl))))onNotify('有照片暂时抠不干净，已为你保留原片。');
          layouts[view] = data;
          setPreviews({key:requests,layouts:{...layouts}});
        } catch (error) {
          if (abort.signal.aborted) return;
          if (view==='all' || view===requestedView.current) {
            setFailure(error instanceof SyntaxError ? '无法连接手账生成服务。' : error instanceof Error ? error.message : '生成失败');
          }
        }
      }
      if (!abort.signal.aborted) setSettledRequest(requests);
    }
    void warm();
    return () => abort.abort();
  }, [requests, canGenerate, attempt]);

  const cached = previews?.key===requests ? previews.layouts : undefined;
  const viewDisplayed: Perspective = cached?.[perspective] ? perspective : 'all';
  const reflowing=!!previews && previews.key!==requests && settledRequest!==requests;
  const current = cached?.[viewDisplayed] ?? previews?.layouts[perspective] ?? previews?.layouts.all;
  useEffect(() => {
    onReady(Object.keys(cached ?? {}) as Perspective[]);
  }, [cached,onReady]);
  const variants = selectedStyle
    ? current?.styleCandidates.filter(l => l.style === selectedStyle) ?? []
    : current?.candidates ?? [];
  const available = variants.length ? variants : current?.candidates ?? [];
  const best = spaciousMode
    ? [...available].sort((a, b) => b.scores.whitespaceRate-a.scores.whitespaceRate)[0]
    : available[0];
  const layout = available.find(l => l.id === variant) ?? best;
  const selectedPhoto = project.photos.find(p => p.id === selection);
  const selectedFrame=layout?.photos.find(f=>f.id===selection);
  const backup=selectedPhoto && (project.photos.find(p=>selectedPhoto.similarCandidateIds?.includes(p.id) && !entries.includes(p.id)) ?? project.photos.find(p=>Boolean(selectedPhoto.groupName) && p.groupName===selectedPhoto.groupName && !entries.includes(p.id)));

  useEffect(() => {
    if (!layout) { onSnapshot(null); return; }
    const hero = layout.photos.find(f => f.role === 'hero');
    const ordered = [hero, ...layout.photos.filter(f => f !== hero)]
      .flatMap(frame => project.photos.filter(photo => photo.id === frame?.id));
    const title = layout.texts.find(t => t.kind === 'title')?.text ?? storyline.generatedTitle;
    const renderPng=()=>renderCanvas(board.current,layout);
    const stops=ordered.flatMap(photo=>layout.photos.filter(f=>f.id===photo.id).map(f=>f.image));
    onSnapshot({title,photos:ordered,renderPng,stops,relations:layout.links,width:layout.width,height:layout.height,
      exportPng:async(excluded)=>{
        const data=await renderCanvas(board.current,layout,excluded);
        const link=document.createElement('a');
        link.href=data;
        link.download=`${title}-拾页.png`;
        link.click();
      }});
    return () => onSnapshot(null);
  }, [layout,project.photos,storyline.generatedTitle,onSnapshot]);


  function cycle() {
    if (!layout || available.length < 2) return;
    const next = available[(available.findIndex(l => l.id === layout.id)+1)%available.length];
    setVariant(next.id);
    setSelection(null);
  }

  useEffect(() => {
    if (gachaSeed !== previousGacha.current) {
      previousGacha.current = gachaSeed;
      cycle();
    }
  }, [gachaSeed]);

  function editText(field: string, value: string,box?:PlogBox) {
    setEditing({ field, value,box });
    setSelection(null);
  }

  useEffect(() => () => {
    cancelDrag.current?.();
    settle.current?.stop();
  }, [layout]);

  function layerEvents(id: string, pos: { x: number; y: number }, boxSize: number, rotation: number,
                       update: ((id: string, x: number, y: number) => void) | undefined, locked = false) {
    return {
      onPointerDown(e: React.PointerEvent<HTMLElement>) {
        if (!e.isPrimary || e.button !== 0) return;
        e.stopPropagation();
        setLayerSelection(id);
        if (!update || locked || !layout || !board.current) return;
        e.preventDefault();
        cancelDrag.current?.();
        settle.current?.stop();
        const element=e.currentTarget;
        const pointerId=e.pointerId;
        const originX=e.clientX,originY=e.clientY;
        const base=`translate(-50%, -50%) rotate(${rotation}deg)`;
        element.style.transform=base;
        let moved=false;
        const position=(pointer:PointerEvent)=>{
          const rect=board.current?.getBoundingClientRect();
          if (!rect?.width || !rect.height) return pos;
          return {x:pos.x+(pointer.clientX-originX)*100/rect.width,
                  y:pos.y+(pointer.clientY-originY)*100/rect.height};
        };
        const track=(pointer:PointerEvent)=>{
          if (pointer.pointerId!==pointerId) return;
          moved ||= Math.hypot(pointer.clientX-originX,pointer.clientY-originY)>3;
          if (!moved) return;
          const point=position(pointer);
          const safe=closestSafe(layout,point.x,point.y,boxSize,rotation);
          const rect=board.current?.getBoundingClientRect();
          if (safe && rect) {
            element.style.transform=`translate(${(safe.x-pos.x)*rect.width/100}px, ${(safe.y-pos.y)*rect.height/100}px) ${base}`;
          }
        };
        const cleanup=()=>{
          window.removeEventListener('pointermove',track,true);
          window.removeEventListener('pointerup',release,true);
          window.removeEventListener('pointercancel',cancelPointer,true);
          if (element.hasPointerCapture(pointerId)) element.releasePointerCapture(pointerId);
          cancelDrag.current=undefined;
        };
        const cancel=()=>{
          cleanup();
          element.style.transform=base;
        };
        const cancelPointer=(pointer:PointerEvent)=>{
          if (pointer.pointerId===pointerId) cancel();
        };
        const release=(pointer:PointerEvent)=>{
          if (pointer.pointerId!==pointerId) return;
          cleanup();
          element.style.transform=base;
          if (!moved && Math.hypot(pointer.clientX-originX,pointer.clientY-originY)<=3) return;
          const point=position(pointer);
          const safe=closestSafe(layout,point.x,point.y,boxSize,rotation);
          if (!safe) return;
          element.style.left=`${safe.x}%`;
          element.style.top=`${safe.y}%`;
          update(id,safe.x,safe.y);
          if (Math.hypot(safe.x-point.x,safe.y-point.y)>2) {
            onNotify('已移至人脸与文字保护区外');
            if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
              const bounce=animate(.92,1,{
                type:'spring',stiffness:490,damping:31,
                onUpdate:value=>{element.style.transform=`${base} scale(${Math.min(1,value)})`;},
                onComplete:()=>{element.style.transform=base;},
              });
              settle.current={stop:()=>{bounce.stop();element.style.transform=base;}};

            }
          }
        };
        cancelDrag.current=cancel;
        element.setPointerCapture(pointerId);
        window.addEventListener('pointermove',track,true);
        window.addEventListener('pointerup',release,true);
        window.addEventListener('pointercancel',cancelPointer,true);
      },
    };
  }

  function penPoint(e: React.PointerEvent<SVGSVGElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    return { x: 1000*(e.clientX-rect.left)/rect.width, y: 1000*(e.clientY-rect.top)/rect.height };
  }

  return (
    <div className="mx-auto min-h-[calc(100vh-56px)] w-full max-w-[760px] px-4 pb-32 pt-8">
      <div className="mb-3 flex flex-wrap justify-between gap-2 border-b border-stone-300 pb-3">
        <div role="group" aria-label="手账风格" className="flex flex-wrap gap-1">
          {styles.map(style => (
            <button key={style} type="button" aria-pressed={(selectedStyle ?? layout?.style) === style}
              className={`${button} ${(selectedStyle ?? layout?.style) === style ? '!border-stone-800 !bg-stone-800 !text-white hover:!bg-stone-700' : ''}`}
              disabled={!current?.styleCandidates.some(l => l.style === style)}
              onClick={() => {
                setSelectedStyle(selectedStyle === style ? null : style);
                setVariant(undefined);
                setSelection(null);
              }}>
              {plogStyles[style]}
            </button>
          ))}
        </div>
        <button type="button" className={button} aria-label="一键同色系融合" aria-pressed={toneHarmonize} disabled={!layout} onClick={()=>setToneHarmonize(v=>!v)}><Droplets size={15}/><span className="sr-only">同色系融合</span></button>
        <button type="button" className={button} disabled={!layout || available.length < 2}
          onClick={cycle}><RotateCw className="h-3.5 w-3.5" aria-hidden />换一版排版</button>
      </div>

      <form className="apple-glass-pill mb-3 flex items-center gap-2 rounded-full px-4 py-2" onSubmit={e=>{e.preventDefault();onUpdatePrompt(promptDraft.trim());}}>
        <input aria-label="选填一句话引导" placeholder="写一句今天的心情或想突出的画面（选填，留空则全自动生成）" maxLength={120} value={promptDraft} onChange={e=>setPromptDraft(e.target.value)} className="min-w-0 flex-1 border-0 bg-transparent py-1 text-sm outline-none placeholder:text-stone-500"/>
        <button type="submit" aria-label="用这句话生成" className={button} disabled={reflowing || promptDraft.trim()===(storyline.plogPrompt??'')}>生成</button>
      </form>
      <div role="group" aria-label="篇幅松紧" className="apple-glass-pill mb-4 inline-flex gap-1 rounded-full p-1">{([['airy','留白'],['balanced','适中'],['rich','多写点']] as const).map(([value,label])=><button type="button" key={value} className={`${button} ${value===(storyline.plogDensity??'balanced')?'bg-white shadow-sm':''}`} aria-pressed={value===(storyline.plogDensity??'balanced')} onClick={()=>onUpdateDensity(value)}>{label}</button>)}</div>
      {layout && failure && <p role="alert" className="mb-3 text-sm text-stone-700">{failure} 已保留上一版画布，你可以缩短这段话后重试。</p>}
      {groupCount > 1 && <div className="mb-4 flex items-center gap-3 text-xs text-stone-700">
        <button className={button} disabled={pageIndex === 0} onClick={() => { setPage(pageIndex-1); setVariant(undefined); }}>上一组</button>
        <span>第 {pageIndex+1} 组 / {groupCount} 组 · 本组 {photos.length} 张</span>
        <button className={button} disabled={pageIndex === groupCount-1} onClick={() => { setPage(pageIndex+1); setVariant(undefined); }}>下一组</button>
      </div>}

      {!layout && <div role="status" className="border border-stone-200 bg-[#faf8f4] px-5 py-8 text-sm text-stone-700">
        {!canGenerate ? (
          <>
            <h1 className="mb-2 text-lg font-semibold text-stone-900">{storyline.generatedTitle}</h1>
            <p>再选 {3-photos.length} 张照片即可生成手账。</p>
            <div className="mt-5 flex flex-wrap gap-2">
              {photos.map(photo => <img key={photo.id} src={photo.url} alt={photo.title} className="h-28 w-auto object-contain" />)}
            </div>
          </>
        ) : settledRequest !== requests ? '正在分析照片并比较排版…'
          : <>
              <p>{failure || '这组照片暂未生成通过保护区与对比度检查的版面。'}</p>
              <button className={`${button} mt-3`} onClick={() => { setSettledRequest(''); setAttempt(attempt+1); }}>重新生成</button>
            </>}
      </div>}

      {perspective!=='all' && viewDisplayed!==perspective && layout &&
        <p className="mb-3 text-xs text-stone-700" role="status">
          {settledRequest===requests ? '这个视角暂未生成。' : '正在准备这位成员的手账…'}
          {settledRequest===requests && <button className={`${button} ml-2`} onClick={()=>{setSettledRequest('');setAttempt(i=>i+1);}}>重试</button>}
        </p>}

      {reflowing && <p role="status" className="mb-2 text-xs text-stone-600">正在重新避脸排版，当前这一版为你保留着…</p>}

      {layout && <>
        <div ref={board} data-perspective={viewDisplayed} className="relative overflow-hidden rounded-[22px] bg-[#faf8f4] shadow-[0_16px_48px_-20px_rgba(28,25,23,.20)]"
          onClick={() => { setSelection(null); setLayerSelection(null); }}>
          <DenseScrapbookPlogStage layout={layout} photos={project.photos} selectedPhotoId={selection}
            onSelectPhoto={photo => { setSelection(selection === photo.id ? null : photo.id); setLayerSelection(null); onPhotoPick(photo); }}
            onEditText={editText} toneHarmonize={toneHarmonize} privacyFaces={privacyFaces} />
          {editing && (()=>{const note=layout.texts.find(t=>t.field===editing.field);const box=editing.box??note?.box??[24,110,240,90];return <motion.form data-inline-text-edit className="apple-popover absolute z-50 grid gap-2 rounded-2xl p-3 shadow-xl" style={{left:`${Math.min(58,box[0]/layout.width*100)}%`,top:`${Math.min(76,box[1]/layout.height*100)}%`,width:'min(320px,90%)'}} initial={{opacity:0,scale:.98}} animate={{opacity:1,scale:1}} onClick={e=>e.stopPropagation()} onSubmit={e=>{e.preventDefault();if(editing.value.trim()){onUpdateText(editing.field,editing.value.trim());setEditing(null);}}}>
            <label className="sr-only" htmlFor="plog-inline-copy">修改这段记忆</label><textarea id="plog-inline-copy" aria-label="修改这段记忆" autoFocus rows={4} maxLength={160} value={editing.value} onChange={e=>setEditing({...editing,value:e.target.value})} className="w-full resize-none rounded-xl border-0 bg-white/70 p-2 text-sm leading-relaxed outline-none focus:ring-1 focus:ring-stone-400" onKeyDown={e=>{if(e.key==='Escape'){e.stopPropagation();setEditing(null);}}}/>
            <div className="flex justify-end gap-2"><button type="button" className={button} onClick={()=>setEditing(null)}>取消</button><button className={button} type="submit">保存记忆</button></div>
          </motion.form>;})()}
          <AnimatePresence>{selectedPhoto && selectedFrame && <motion.div data-photo-quick-bar role="toolbar" aria-label="照片快捷操作"
            initial={{opacity:0,y:5,scale:.97}} animate={{opacity:1,y:0,scale:1}} exit={{opacity:0,y:5,scale:.97}} transition={{type:'spring',stiffness:500,damping:35}}
            className="apple-glass-pill absolute z-40 flex gap-1 rounded-full p-1.5 shadow-lg" style={{translate:"-50% -100%",left:`${Math.max(22,Math.min(78,(selectedFrame.box[0]+selectedFrame.box[2]/2)/layout.width*100))}%`,top:`${Math.max(5,selectedFrame.box[1]/layout.height*100-1)}%`}}
            onClick={e=>e.stopPropagation()}>
            <button aria-label="设为 C 位主图" disabled={reflowing} className={button} onClick={()=>{onChangePhotoRole(selectedPhoto.id,'hero');setSelection(null);}}>C 位</button>
            <button aria-label="切换透明白边抠图" disabled={reflowing} className={button} onClick={()=>{setCutoutOverrides(v=>({...v,[selectedPhoto.id]:!selectedFrame.cutoutUrl}));setSelection(null);}}>抠贴纸</button>
            <button aria-label="换一张同场备选图" disabled={reflowing || !backup} title={backup?'换一张同场备选图':'这个场景还没有备选照片'} className={button} onClick={()=>{if(backup)onSwapCandidatePhoto(selectedPhoto.id,backup.id);setSelection(null);}}>换一张</button>
          </motion.div>}</AnimatePresence>
          {project.stickers.filter(s=>s.id!=='stk_charm').map(sticker => {
            const extent = 96*sticker.scale;
            const pos = closestSafe(layout, sticker.x, sticker.y, extent, sticker.rotation);
            if (!pos) return null;
            const selected = layerSelection === sticker.id;
            return <button type="button" key={sticker.id} aria-label={sticker.label} aria-pressed={selected}
              data-export-layer="sticker" data-source-photo={sticker.sourcePhotoId} className="absolute z-10 aspect-square touch-none cursor-grab select-none active:cursor-grabbing"
              style={{ left: `${pos.x}%`, top: `${pos.y}%`, width: `${100*extent/layout.width}%`,
                transform: `translate(-50%, -50%) rotate(${sticker.rotation}deg)` }}
              {...layerEvents(sticker.id, pos, extent, sticker.rotation, onUpdateStickerPos, sticker.isLocked)}
              onClick={e => { e.stopPropagation(); setLayerSelection(sticker.id); }}>
              <img src={sticker.imageUrl} alt="" draggable={false}
                className={`pointer-events-none h-full w-full object-contain ${selected ? 'outline outline-1 outline-stone-800' : ''}`}
                style={{ filter: sticker.hasBorder ? 'drop-shadow(1px 1px 0 white) drop-shadow(-1px -1px 0 white)' : undefined }} />
            </button>;
          })}
          {storyline.doodles.filter(d=>!/^dd\d+$/.test(d.id)).map(item => {
            const pos = closestSafe(layout, item.x, item.y, 48, item.rotation);
            if (!pos) return null;
            return <button type="button" key={item.id} aria-label={item.label} aria-pressed={layerSelection === item.id}
              data-export-layer="doodle" className="absolute z-10 aspect-square touch-none cursor-grab"
              style={{ left: `${pos.x}%`, top: `${pos.y}%`, width: `${4800/layout.width}%`,
                transform: `translate(-50%,-50%) rotate(${item.rotation}deg)` }}
              {...layerEvents(item.id, pos, 48, item.rotation, onUpdateDoodlePos)}
              onClick={e => { e.stopPropagation(); setLayerSelection(item.id); }}>
              <Doodle item={item} />
            </button>;
          })}
          <svg data-export-pen viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden
            className={`absolute inset-0 z-20 h-full w-full ${penActive ? 'cursor-crosshair touch-none' : 'pointer-events-none'}`}
            onPointerDown={e => {
              if (!penActive || !e.isPrimary || e.button !== 0) return;
              e.currentTarget.setPointerCapture(e.pointerId);
              drawing.current = { id: `stroke-${Date.now()}`, color: penColor, width: 4, points: [penPoint(e)] };
              setStroke(drawing.current);
            }}
            onPointerMove={e => {
              if (!drawing.current) return;
              drawing.current = { ...drawing.current, points: [...drawing.current.points, penPoint(e)] };
              setStroke(drawing.current);
            }}
            onPointerUp={() => {
              if (drawing.current && drawing.current.points.length > 1) onAddStroke(drawing.current);
              drawing.current = null;
              setStroke(null);
            }}
            onPointerCancel={() => { drawing.current = null; setStroke(null); }}>
            {[...strokes, ...(stroke ? [stroke] : [])].map(s => <polyline key={s.id}
              fill="none" stroke={s.color} strokeWidth={s.width} strokeLinecap="round" strokeLinejoin="round"
              points={s.points.map(p => `${p.x},${p.y}`).join(' ')} />)}
          </svg>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {project.stickers.filter(s => s.id === layerSelection).map(s => <React.Fragment key={s.id}>
            <button className={button} aria-label="放大贴纸" onClick={() => onUpdateStickerProps(s.id, { scale: Math.min(1.6, s.scale+.15) })}><ZoomIn className="h-4 w-4" /></button>
            <button className={button} aria-label="缩小贴纸" onClick={() => onUpdateStickerProps(s.id, { scale: Math.max(.6, s.scale-.15) })}><ZoomOut className="h-4 w-4" /></button>
            <button className={button} aria-label="旋转贴纸" onClick={() => onUpdateStickerProps(s.id, { rotation: s.rotation+15 })}><RotateCw className="h-4 w-4" /></button>
            <button className={button} aria-pressed={s.hasBorder} onClick={() => onUpdateStickerProps(s.id, { hasBorder: !s.hasBorder })}>描边</button>
            <button className={button} aria-pressed={!!s.isLocked} onClick={() => onUpdateStickerProps(s.id, { isLocked: !s.isLocked })}>{s.isLocked ? '解锁贴纸' : '固定贴纸'}</button>
            <button className={button} onClick={() => { onDeleteSticker(s.id); setLayerSelection(null); }}><Trash2 className="h-4 w-4" />移除贴纸</button>
          </React.Fragment>)}
          {storyline.doodles.some(d => d.id === layerSelection) && layerSelection &&
            <button className={button} onClick={() => { onDeleteDoodle(layerSelection); setLayerSelection(null); }}>移除涂鸦</button>}
          {!hasAddedBtsSticker && onAddBtsSticker && <button className={button} onClick={onAddBtsSticker}>添加幕后贴纸</button>}
          {!hasGrownCandidNode && onGrowCandidNode && <button className={button} onClick={onGrowCandidNode}>添加掌镜视角</button>}

        </div>
        <PlogScorePanel layout={layout} />
      </>}
    </div>
  );
}
