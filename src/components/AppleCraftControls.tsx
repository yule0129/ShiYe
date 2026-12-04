import type {DepthMode} from '../../shared/depthPop.mjs';
import {ReactNode,useEffect,useId,useLayoutEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import {AnimatePresence,motion,useDragControls,useReducedMotion} from 'framer-motion';
import {Check,ChevronLeft,ChevronRight,Info,Palette,PenLine,Sparkles,StickyNote,Ticket,X} from 'lucide-react';

export function SlidingSegmented<T extends string>({value,onChange,options,label}:{value:T;onChange:(value:T)=>void;options:{value:T;label:string;disabled?:boolean;icon?:ReactNode}[];label:string}){
 const track=useRef<HTMLDivElement>(null),[thumb,setThumb]=useState({x:0,w:0});
 useLayoutEffect(()=>{
  const measure=()=>{const active=track.current?.querySelector<HTMLElement>('[aria-pressed="true"]');if(active)setThumb({x:active.offsetLeft,w:active.offsetWidth});};
  measure();const observer=new ResizeObserver(measure);if(track.current)observer.observe(track.current);
  let live=true;void document.fonts.ready.then(()=>{if(live)measure();});return()=>{live=false;observer.disconnect();};
 },[value,options.map(o=>o.value+o.label).join('|')]);
 return <div ref={track} className="apple-sliding-track" role="group" aria-label={label}><span aria-hidden className="apple-sliding-thumb" style={{width:thumb.w,transform:`translate3d(${thumb.x}px,0,0)`}}/>{options.map(option=><button key={option.value} type="button" disabled={option.disabled} aria-pressed={value===option.value} onClick={()=>onChange(option.value)}>{option.icon}{option.label}</button>)}</div>;
}

export function CraftSheet({open,onClose,title,children,compact=false}:{open:boolean;onClose:()=>void;title:string;children:ReactNode;compact?:boolean}){
 const reduced=useReducedMotion(),drag=useDragControls(),surface=useRef<HTMLElement>(null),id=useId();
 useEffect(()=>{
  if(!open)return;const previous=document.activeElement as HTMLElement|null,overflow=document.body.style.overflow;document.body.style.overflow='hidden';
  const frame=requestAnimationFrame(()=>surface.current?.focus());
  const key=(e:KeyboardEvent)=>{if(e.key==='Escape')onClose();if(e.key==='Tab'){const buttons=surface.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input,select,textarea,[tabindex="0"]');if(!buttons?.length)return;const first=buttons[0],last=buttons[buttons.length-1];if(e.shiftKey&&(document.activeElement===first||document.activeElement===surface.current)){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}};
  document.addEventListener('keydown',key);return()=>{cancelAnimationFrame(frame);document.removeEventListener('keydown',key);document.body.style.overflow=overflow;previous?.focus();};
 },[open]);
 return createPortal(<AnimatePresence>{open&&<motion.div className={`v51-sheet-backdrop ${compact?'v51-compact':''}`} initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} transition={{duration:reduced?0:.18}} onClick={e=>{if(e.target===e.currentTarget)onClose();}}><motion.section ref={surface} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1} className="apple-liquid-glass v51-sheet" initial={{y:reduced?0:48,opacity:0}} animate={{y:0,opacity:1}} exit={{y:reduced?0:48,opacity:0}} transition={{type:'spring',stiffness:420,damping:38}} drag="y" dragControls={drag} dragListener={false} dragConstraints={{top:0,bottom:0}} dragElastic={{top:0,bottom:.32}} onDragEnd={(_,info)=>{if(info.offset.y>95||info.velocity.y>650)onClose();}}>
  <div className="v51-sheet-handle" onPointerDown={e=>drag.start(e)}><span className="apple-grabber"/></div><header><h2 id={id}>{title}</h2><button type="button" className="v51-done" onClick={onClose} aria-label={`关闭${title}`}>完成</button></header><div className="v51-sheet-content">{children}</div>
 </motion.section></motion.div>}</AnimatePresence>,document.body);
}

export const CRAFT_THEMES:Record<string,{label:string;color:string;halo:string}>={
 dark_chalkboard:{label:'墨绿黑板',color:'#29473d',halo:'#537465'},bw_editorial:{label:'黑白杂志',color:'#44413b',halo:'#979086'},warm_paper:{label:'暖纸拼贴',color:'#d1b993',halo:'#d6bda0'},blur_cinema:{label:'模糊电影',color:'#554a41',halo:'#958071'},sunny_calendar:{label:'晴日日历',color:'#e4b45c',halo:'#d8b460'},sky_bleed:{label:'天空留白',color:'#bfd8df',halo:'#b3d7df'},
};
export const CARRIER_LABELS:Record<string,string>={auto:'自动',bare:'纯手写',sticky_note:'便签',receipt:'票根'};
const carrierIcons:Record<string,ReactNode>={auto:<Sparkles size={15}/>,bare:<PenLine size={15}/>,sticky_note:<StickyNote size={15}/>,receipt:<Ticket size={15}/>};
export function AppearancePicker({theme,carrier,busy,onTheme,onCarrier,offline=false,children}:{theme:string;carrier:string;busy?:boolean;onTheme:(t:string)=>void;onCarrier:(c:string)=>void;offline?:boolean;children?:ReactNode}){
 return <><h3 className="v51-field-heading">纸页风格</h3><div className="v51-theme-grid" role="group" aria-label={offline?'离线手账风格':'手账风格'}>{Object.entries(CRAFT_THEMES).map(([key,item])=><button key={key} disabled={busy} type="button" aria-pressed={theme===key} onClick={()=>onTheme(key)}><span className={`v51-paper-swatch swatch-${key}`} style={{backgroundColor:item.color}}/><span>{item.label}</span>{theme===key&&<Check size={15}/>}</button>)}</div><h3 className="v51-field-heading">文字载体</h3><SlidingSegmented value={carrier} onChange={onCarrier} label={offline?'离线文字载体':'文字载体'} options={Object.entries(CARRIER_LABELS).filter(([key])=>!offline||key!=='auto').map(([key,label])=>({value:key,label,disabled:busy,icon:carrierIcons[key]}))}/>{children}</>;
}

export function DepthPicker({value,onChange,busy}:{value:DepthMode;onChange:(mode:DepthMode)=>void;busy?:boolean}){
 const options: {value:DepthMode;label:string}[]=[{value:'auto',label:'自动'},{value:'on',label:'开启'},{value:'off',label:'关闭'}];
 return <><h3 className="v51-field-heading">主体破框</h3><SlidingSegmented label="主体破框" value={value}
  options={options.map(option=>({...option,disabled:busy}))} onChange={mode=>onChange(mode as DepthMode)}/></>;
}

export function EvidenceChip({contrast,faceRate,overlap,rows,explanation}:{contrast:number;faceRate:number;overlap:number;rows:[string,string][];explanation?:string}){
 const [open,setOpen]=useState(false);
 return <><button className="v51-evidence-chip" data-v51-evidence onClick={()=>setOpen(true)} aria-label="护栏详情"><Info size={13}/><span>护栏详情</span></button><CraftSheet open={open} onClose={()=>setOpen(false)} title="排版检验" compact><div className="v51-evidence-list">{rows.map(([key,value])=><div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</div>{explanation&&<p className="v51-evidence-note">{explanation}</p>}</CraftSheet></>;
}
export function PageDots({page,count,onChange,disabled}:{page:number;count:number;onChange:(n:number)=>void;disabled?:boolean}){
 if(count<=1)return null;
 return <div className="v51-page-dots" aria-label="手账页码"><button aria-label="上一页手账" disabled={disabled||page===0} onClick={()=>onChange(page-1)}><ChevronLeft size={17}/></button>{Array.from({length:count},(_,i)=><button key={i} aria-label={`第 ${i+1} 页`} aria-current={i===page?'page':undefined} disabled={disabled} onClick={()=>onChange(i)}><span/></button>)}<button aria-label="下一页手账" disabled={disabled||page===count-1} onClick={()=>onChange(page+1)}><ChevronRight size={17}/></button></div>;
}
