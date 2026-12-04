/** Bounded handwriting: capacity-aware copy, measured fitting, substrate-only ink. */
import { escapeHTML, TYPE_SCALE } from './tokens.mjs';

import {sentenceSegments,handwritingLines} from '../../shared/plogLayout.mjs';
export {sentenceSegments,handwritingLines} from '../../shared/plogLayout.mjs';
function lineHTML(text, columns, index) {
  return handwritingLines(text, columns).map((line, i) => {
    const indent = [-2, 5, 1, 8, -1, 3][(i+index)%6];
    const tilt = [-.5, .4, -.8, .7, .2][(i+index)%5];
    const scale = [.99, 1.02, .98, 1.01, 1.03][(i+index)%5];
    const content = i === 0 ? `<span class="rn-target">${escapeHTML(line.slice(0, 5))}</span>${escapeHTML(line.slice(5))}` : escapeHTML(line);
    return `<span class="hw-line" style="margin-left:${indent}px;transform:rotate(${tilt}deg);font-size:${scale}em">${content}</span>`;
  }).join('');
}
function metaHTML(text,width){return text?`<span class="meta-strip" style="max-width:${width}px">${escapeHTML(text).replace(/(\d{2}\/\d{2})/g,'<span class="page-counter">$1</span>')}</span>`:'';}
export function renderHandwrittenBlock(text, opts) {
  const { x, y, w, h, angle, target, index, carrierMode = 'bare' } = opts;
  const carrier = index === 0 && carrierMode !== 'bare' ? (carrierMode === 'receipt' ? ' carrier-receipt' : ' carrier-sticky') : '';
  return `<section class="journal text-block ${index ? 'body' : 'lead'}${carrier}" data-meta-strip="${escapeHTML(opts.metaStrip??'')}" data-source-text="${escapeHTML(text)}" data-pocket='${escapeHTML(JSON.stringify({x,y,w,h}))}' data-angle="${angle}" data-index="${index}" data-target="${target}" style="left:${x}px;top:${y}px;width:${w}px;transform:rotate(${angle}deg)">${lineHTML(text, opts.columns ?? 12, index)}${metaHTML(opts.metaStrip,w-40)}</section>`;
}

/** Browser-only fitting, imported normally by doodles.mjs. No text is dropped. */
export function fitHandwriting() {
  const rect = el => { const b = el.getBoundingClientRect(); return {x:b.x,y:b.y,w:b.width,h:b.height}; };
  const overlap = (a,b,gap=0) => a.x < b.x+b.w+gap && a.x+a.w+gap > b.x && a.y < b.y+b.h+gap && a.y+a.h+gap > b.y;
  const photos = [...document.querySelectorAll('.photo')].map(rect);
  const blocked = [...document.querySelectorAll('.title,.music,.rec')].map(rect);
  const canvas = document.createElement('canvas'), pen = canvas.getContext('2d');
  let leadSize = 28;
  for (const el of document.querySelectorAll('.journal')) {
    const p = JSON.parse(el.dataset.pocket), index = Number(el.dataset.index), text = el.dataset.sourceText;
    const base = index ? Math.floor(Math.min(26, leadSize/1.08)*2)/2 : 28;
    const minimum = 21;
    const style = getComputedStyle(el);
    const paddingX = parseFloat(style.paddingLeft)+parseFloat(style.paddingRight);
    const paddingY = parseFloat(style.paddingTop)+parseFloat(style.paddingBottom);
    let fitted = false, lastFailure;
    for (let size = base; size >= minimum-.001 && !fitted; size -= .5) {
      el.style.fontSize = size+'px';
      pen.font = `${size}px ${style.fontFamily}`;
      const advance = Math.max(1, pen.measureText('今天的心情').width/5);
      const contentWidth = p.w-paddingX-20;
      const maxColumns = Math.min(22, Math.floor(contentWidth/advance));
      for (let columns = maxColumns; columns >= Math.max(5,maxColumns-2) && !fitted; columns--) {
        el.innerHTML = lineHTML(text, columns, index)+metaHTML(el.dataset.metaStrip,p.w-paddingX-24);
        el.style.width = 'max-content';
        for (const leading of [index ? 1.32 : 1.28, 1.25, 1.21, 1.18]) {
          el.style.lineHeight = String(leading);
          el.style.left = p.x+'px'; el.style.top = p.y+'px';
          let b = rect(el);
          el.style.left = (p.x+2+p.x-b.x)+'px';
          el.style.top = (p.y+2+p.y-b.y)+'px';
          b = rect(el);
          const range = document.createRange(); range.selectNodeContents(el);
          const ink = range.getBoundingClientRect();
          let footprint = {x:Math.min(b.x,ink.x),y:Math.min(b.y,ink.y),w:Math.max(b.x+b.w,ink.right)-Math.min(b.x,ink.x),h:Math.max(b.y+b.h,ink.bottom)-Math.min(b.y,ink.y)};
          el.style.left = (parseFloat(el.style.left)+p.x+2-footprint.x)+'px';
          el.style.top = (parseFloat(el.style.top)+p.y+2-footprint.y)+'px';
          b = rect(el);
          const actualInk = range.getBoundingClientRect();
          footprint = {x:Math.min(b.x,actualInk.x),y:Math.min(b.y,actualInk.y),w:Math.max(b.x+b.w,actualInk.right)-Math.min(b.x,actualInk.x),h:Math.max(b.y+b.h,actualInk.bottom)-Math.min(b.y,actualInk.y)};
          const inPocket = footprint.x >= p.x && footprint.y >= p.y && footprint.x+footprint.w <= p.x+p.w && footprint.y+footprint.h <= p.y+p.h;
          lastFailure = {p,footprint,inPocket,fontSize:size,columns,photoHits:photos.map((photo,i)=>overlap(footprint,photo,10)?i:null).filter(i=>i!==null),blockHits:blocked.filter(other=>overlap(footprint,other,8))};
          if (!inPocket || photos.some(photo=>overlap(footprint,photo,10)) || blocked.some(other=>overlap(footprint,other,8))) continue;
          el.dataset.copyfit = JSON.stringify({fontSize:size,lineHeight:leading,columns,pocket:p,renderedBounds:b,paddingX,paddingY});
          blocked.push(footprint); fitted = true;
          if (index === 0) leadSize = size;
          break;
        }
      }
    }
    if (!fitted) throw Error(`Copy does not fit safe ${document.querySelector('#page').className} pocket ${index}: ${JSON.stringify(lastFailure)}`);
  }
}
export async function placeHandwriting(page) {
  await page.waitForFunction(() => window.V42Doodles?.fitHandwriting);
  await page.evaluate(() => window.V42Doodles.fitHandwriting());
}
export const TYPOGRAPHY_CSS = `
  .text-block,.note{position:absolute;z-index:7;padding:0;border:0;background:none;transform-origin:center;color:var(--ink)}
  .title{font:${TYPE_SCALE.title}px/.96 Caveat;letter-spacing:-1.7px;transform:rotate(-2deg)}
  .journal{font:26px/1.32 var(--hand);white-space:normal;line-break:strict}
  .journal.lead{font-size:28px;letter-spacing:.1px}
  .hw-line{display:block;width:max-content;white-space:nowrap;transform-origin:left center}
  .note{font:${TYPE_SCALE.note}px/1.32 var(--hand);white-space:nowrap;transform:rotate(-2deg)}
  figcaption{position:absolute;bottom:8px;left:12px;font:${TYPE_SCALE.caption}px/1.2 var(--hand);color:#26211B;white-space:nowrap}
  .page-counter{white-space:nowrap;display:inline-block}
  .meta-strip{display:block;font:14px/1.45 var(--hand);white-space:normal;line-break:strict;margin-top:10px;padding-top:7px;border-top:1px solid currentColor;opacity:1;letter-spacing:.3px}
  .title .title-context{font:22px/1.2 var(--hand);display:block;letter-spacing:0;margin-top:6px}
  .structured .note{font-size:14px}
  .rec{position:absolute;left:55px;top:24px;font:20px Caveat;color:#FAF8F4;z-index:7}
`;

/** One low-cost substrate sample. Unsafe ink is rejected, never covered by paper. */
export async function resolveContrastInk(page) {
  const hide = await page.addStyleTag({content:'.text-block,.text-block *,.note,figcaption{color:transparent!important;text-shadow:none!important}[data-rough-notation]{visibility:hidden!important}'});
  const image = await page.screenshot({type:'jpeg',quality:65,scale:'css'});
  await hide.evaluate(el=>el.remove());
  await page.evaluate(async base64 => {
    const image = new Image(); image.src='data:image/jpeg;base64,'+base64; await image.decode();
    const canvas=document.createElement('canvas'); canvas.width=900;canvas.height=1200;
    const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0,900,1200);
    const pixels=ctx.getImageData(0,0,900,1200).data;
    const linear=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;};
    const luma=(r,g,b)=>.2126*linear(r)+.7152*linear(g)+.0722*linear(b);
    const dark=luma(15,13,11),light=luma(250,248,244);
    const ratio=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    const rect=el=>el.getBoundingClientRect();
    const overlap=(a,b,gap=0)=>a.left<b.right+gap&&a.right+gap>b.left&&a.top<b.bottom+gap&&a.bottom+gap>b.top;
    const measure=el=>{
      const pieces=el.matches('.journal')?[...el.querySelectorAll('.hw-line,.meta-strip')]:[el],values=[];
      for(const piece of pieces){const range=document.createRange();range.selectNodeContents(piece);const b=range.getBoundingClientRect();
        for(let y=Math.max(0,Math.ceil(b.top));y<Math.min(1200,b.bottom);y+=2)for(let x=Math.max(0,Math.ceil(b.left));x<Math.min(900,b.right);x+=2){const i=(y*900+x)*4;values.push(luma(pixels[i],pixels[i+1],pixels[i+2]));}
      }
      if(!values.length)throw Error('Empty text pixel sample');
      const mean=values.reduce((a,b)=>a+b,0)/values.length,std=Math.sqrt(values.reduce((s,x)=>s+(x-mean)**2,0)/values.length);
      const stats=ink=>{const ratios=values.map(x=>ratio(ink,x)).sort((a,b)=>a-b);return {contrast:ratio(ink,mean),p10:ratios[Math.floor(ratios.length*.1)]};};
      const d=stats(dark),l=stats(light),useDark=Math.min(d.contrast,d.p10)>=Math.min(l.contrast,l.p10);
      return {mean,std,count:values.length,useDark,chosen:useDark?d:l};
    };
    window.__contrastAudit=[];
    for(const el of document.querySelectorAll('.text-block,.note,figcaption')) {
      let measured=measure(el);
      if(el.matches('.note')&&Math.min(measured.chosen.contrast,measured.chosen.p10)<7){
        const blockers=[...document.querySelectorAll('.photo,.text-block,.music,.rec,figcaption,[data-sticker],.note')].filter(other=>other!==el);
        for(const position of JSON.parse(el.dataset.safePositions??'[]')){
          el.style.left=position.x+'px';el.style.top=position.y+'px';const bounds=rect(el);
          if(blockers.some(other=>overlap(bounds,rect(other),other.matches('.note')?28:12)))continue;
          const notes=[...document.querySelectorAll('.note')],index=notes.indexOf(el),above=notes[index-1],below=notes[index+1];
          if(above&&bounds.top<rect(above).bottom+18)continue;
          if(below&&bounds.bottom+18>rect(below).top)continue;
          const trial=measure(el);if(Math.min(trial.chosen.contrast,trial.chosen.p10)>=7){measured=trial;break;}
        }
        if(Math.min(measured.chosen.contrast,measured.chosen.p10)<7){el.remove();continue;}
      }
      const {mean,std,count,useDark,chosen}=measured;
      el.style.color=useDark?'#0F0D0B':'#FAF8F4';el.style.textShadow=useDark?'none':'0 1px 4px rgba(0,0,0,.28)';
      window.__contrastAudit.push({text:el.textContent,meanRelativeLuminance:mean,luminanceStd:std,sampledPixels:count,ink:el.style.color,contrastRatio:chosen.contrast,lowerDecileContrast:chosen.p10,carrier:el.classList.contains('carrier-sticky')?'sticky_note':el.classList.contains('carrier-receipt')?'receipt':'bare'});
    }
  },image.toString('base64'));
}
