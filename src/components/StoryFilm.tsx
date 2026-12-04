import { useEffect, useRef, useState } from 'react';
import { useReducedMotion } from 'framer-motion';
import { CanvasSnapshot } from './PlogPageCanvas';
import { workspaceButton } from './AlbumImportStage';

export function StoryFilm({snapshot}: {snapshot: CanvasSnapshot}) {
  const [image,setImage]=useState('');
  const [error,setError]=useState('');
  const [playing,setPlaying]=useState(false);
  const viewport=useRef<HTMLDivElement>(null);
  const imageElement=useRef<HTMLImageElement>(null);
  const animation=useRef<Animation>();
  const reduce=useReducedMotion();
  useEffect(()=>{
    let active=true;
    snapshot.renderPng().then(data=>{if(active)setImage(data);})
      .catch(()=>{if(active)setError('短片画面未生成。');});
    return ()=>{active=false;};
  },[snapshot]);
  useEffect(()=>{
    if (!image || !viewport.current || !imageElement.current || reduce) return;
    const wrapper=viewport.current;
    const picture=imageElement.current;
    const fit=()=>{
      const w=wrapper.clientWidth,h=wrapper.clientHeight;
      const full=Math.min(w/snapshot.width,h/snapshot.height);
      const key=[{transform:`translate(${(w-snapshot.width*full)/2}px,${(h-snapshot.height*full)/2}px) scale(${full})`}];
      for (const [x,y,bw,bh] of snapshot.stops) {
        const scale=Math.max(full,Math.min(w/(bw*1.38),h/(bh*1.37)));
        key.push({transform:`translate(${w/2-(x+bw/2)*scale}px,${h/2-(y+bh/2)*scale}px) scale(${scale})`});
      }
      animation.current?.cancel();
      animation.current=picture.animate([...key,key[0]],{
        duration:Math.max(4200,snapshot.stops.length*1900),fill:'both',easing:'ease-in-out',
      });
      animation.current.pause();
      animation.current.currentTime=0;
      setPlaying(false);
      animation.current.onfinish=()=>setPlaying(false);
    };
    fit();
    const resize=new ResizeObserver(fit);
    resize.observe(wrapper);
    return ()=>{resize.disconnect();animation.current?.cancel();};
  },[image,snapshot,reduce]);
  return <section>
    <div ref={viewport} className="relative aspect-video overflow-hidden rounded bg-[#26231f]">
      {image && <img ref={imageElement} src={image} alt={snapshot.title}
        className={reduce ? 'h-full w-full object-contain' : 'absolute left-0 top-0 max-w-none origin-top-left'}
        style={reduce?undefined:{width:snapshot.width,height:snapshot.height}} />}
      {!image && <p className="p-5 text-sm text-white" role="status">{error || '正在合成当前手账…'}</p>}
    </div>
    {!reduce && <div className="mt-3 flex gap-2">
      <button disabled={!image} className={workspaceButton} onClick={()=>{
        if (playing) animation.current?.pause();
        else animation.current?.play();
        setPlaying(v=>!v);
      }}>{playing?'暂停':'播放'}</button>
      <button disabled={!image} className={workspaceButton} onClick={()=>{
        if (!animation.current) return;
        animation.current.currentTime=0;
        animation.current.play();
        setPlaying(true);
      }}>从头播放</button>
    </div>}
  </section>;
}
