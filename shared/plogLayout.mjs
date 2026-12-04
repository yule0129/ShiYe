/** Pure layout contract shared by offline browser and server renderer. No platform dependencies. */
export const PAGE = { width: 900, height: 1200 };
export const TYPE_SCALE = { title: 96, journal: 27, note: 19, caption: 15 };
export const DESIGN_BUDGET = {
  maxArrowsPerPage: 1,
  minArrowDistancePx: 24,
  maxArrowDistancePx: 155,
  maxRoughNotationsPerPage: 2,
  maxStickersPerPage: 2,
};
export const THEMES = {
  warm_paper: { paper: '#d2c0a0', ink: '#26211B', accent: '#8C2F24', highlight: '#e0b85c66', font: 'ZCOOLKuaiLe', title: 'Little<br>things', diary: true },
  dark_chalkboard: { paper: '#213b34', ink: '#FAF8F4', accent: '#ffffff', highlight: '#dcd8b8', font: 'LongCang', title: 'THIS<br>IS US', diary: true },
  blur_cinema: { paper: '#202427', ink: '#FAF8F4', accent: '#ffffff', highlight: '#eee9bc55', font: 'LongCang', title: 'Daily', diary: false },
  sunny_calendar: { paper: '#eab64b', ink: '#26211B', accent: '#993d2f', highlight: '#fff1a788', font: 'ZCOOLKuaiLe', title: '2026', diary: false },
  bw_editorial: { paper: '#151413', ink: '#FAF8F4', accent: '#ffffff', highlight: '#e4d3ab', font: 'MaShanZheng', title: 'on<br>repeat', diary: true },
  sky_bleed: { paper: '#a9c9d6', ink: '#26211B', accent: '#ffffff', highlight: '#f8e58d77', font: 'MaShanZheng', title: 'JUNE', diary: false },
};
export const FONT_NAMES = ['LongCang-Regular', 'ZCOOLKuaiLe-Regular', 'MaShanZheng-Regular', 'Caveat'];

const box = (x, y, w, h) => ({ x, y, w, h });
export const pocket = (x, y, w, h) => ({ x, y, w, h });
const caption = (x, y, w, h, angle, target, columns = 12) => ({ ...pocket(x, y, w, h), angle, target, columns });
function cluster(x, y, w, h, count, columns = 2) {
  if (!count) return [];
  columns = Math.min(columns, count);
  const rows = Math.ceil(count / columns), overlap = 12;
  return Array.from({ length: count }, (_, i) => box(
    x + i % columns * (w / columns - overlap),
    y + Math.floor(i / columns) * (h / rows - (columns === 1 ? 0 : overlap)) + i % columns * 8,
    w / columns + overlap, h / rows + (columns === 1 ? -3 : overlap),
  ));
}
export function blueprint(theme, count, variation = {}) {
  const plans = {
    warm_paper: {
      photos: [box(32, 32, 510, 490), box(415, 465, 450, 395), ...cluster(32, 850, 820, 300, count - 2)],
      title: box(560, 40, 305, 165),
      captions: [caption(575, 245, 275, 190, 1.2, 0), caption(45, 560, 320, 235, -1.2, 1)],
    },
    dark_chalkboard: {
      photos: [...cluster(32, 32, 820, 450, Math.min(2, count)), ...cluster(395, 485, 470, 675, count - 2, count >= 5 ? 2 : 1)],
      title: box(50, 510, 320, 160),
      captions: [caption(50, 715, 320, 190, -1.2, 1), caption(55, 940, 310, 200, 1.2, count - 1)],
    },
    blur_cinema: {
      photos: [...cluster(32, 75, 820, 365, Math.ceil(count / 2)), ...cluster(32, 755, 820, 400, Math.floor(count / 2))],
      title: box(45, 500, 290, 140),
      captions: [caption(365, 485, 485, 110, -1, 0, 16), caption(365, 607, 485, 120, 1, count - 1, 16)],
    },
    sunny_calendar: {
      photos: [box(32, 180, 540, 490), box(360, 670, 500, 480), ...cluster(32, 840, 315, 310, count - 2, 1)],
      title: box(45, 24, 440, 120),
      captions: [caption(600, 225, 255, 370, 1, 0), caption(45, 695, 290, 125, -1, 1)],
    },
    bw_editorial: {
      photos: cluster(30, 35, 555, 1115, count, count >= 4 ? 2 : 1),
      title: box(625, 55, 250, 200),
      captions: [caption(625, 340, 245, 300, -1, 0, 9), caption(625, 690, 245, 310, 1, 1, 9)],
    },
    sky_bleed: {
      photos: [...cluster(32, 285, 820, 455, Math.ceil(count / 2)), ...cluster(32, 755, 820, 395, Math.floor(count / 2))],
      title: box(55, 30, 430, 140),
      captions: [caption(515, 18, 355, 90, 1, 0, 14), caption(515, 128, 355, 132, -1, count - 1, 14)],
    },
  };
  const plan = plans[theme];
  if (!plan) throw Error(`Unknown blueprint: ${theme}`);
  if (count <= 3 && theme === 'bw_editorial') {
    plan.photos = plan.photos.map((slot,i)=>({...slot,y:slot.y+i*(count===2?20:15)}));
  }
  if (count === 4 && theme === 'bw_editorial') {
    plan.photos = plan.photos.map((slot, i) => ({ ...slot, y: slot.y + (i >= 2 ? 36 : 0) }));
  }
  if (count >= 5 && theme === 'bw_editorial') {
    plan.photos = plan.photos.map((slot, i) => box(
      i % 2 ? 235 : 30, 35 + Math.floor(i / 2) * 340 + (i % 2 ? 110 : 0), 385, 340));
    plan.title = box(640, 55, 235, 200);
    plan.captions = [caption(650, 340, 225, 310, -1, 0, 8), caption(645, 690, 230, 305, 1, 1, 8)];
  }
  if (count >= 5 && theme === 'dark_chalkboard') {
    plan.photos = [...plan.photos.slice(0, 2), ...plan.photos.slice(2).map((slot, i) => box(
      i % 2 ? 585 : 395, 485 + Math.floor(i / 2) * 325 + (i % 2 ? 70 : 0), 280, 280))];
  }
  if (count >= 5 && theme === 'warm_paper') {
    plan.photos = [box(32, 32, 510, 440), box(415, 415, 450, 330), ...cluster(32, 745, 825, 415, count - 2, 2)];
    plan.captions = [caption(575, 245, 275, 140, 1, 0), caption(45, 515, 320, 205, -1, 1)];
  }
  if (count >= 4 && theme === 'sunny_calendar') {
    plan.photos = [box(32, 175, 485, 415), box(445, 435, 420, 365), ...cluster(32, 810, 830, 345, count - 2, Math.min(3, count - 2))];
    plan.captions = [caption(600, 230, 255, 175, 1, 0), caption(45, 620, 290, 170, -1, 1)];
    if (count === 6) {
      plan.photos = [box(32, 175, 485, 415), box(445, 435, 420, 365), box(505, 685, 345, 160), ...cluster(32, 850, 830, 300, 3, 3)];
      plan.captions[1] = caption(45, 620, 290, 190, -1, 1);
    }
  }
  if (count === 2) {
    if (theme === 'warm_paper') {
      plan.photos = [box(32, 32, 510, 625), box(415, 530, 450, 625)];
      plan.captions[0] = caption(575, 245, 275, 260, 1, 0);
      plan.captions[1] = caption(45, 755, 320, 360, -1, 1);
    }
    if (theme === 'dark_chalkboard') plan.photos = [box(32, 32, 820, 460), box(400, 505, 450, 650)];
    if (theme === 'sunny_calendar') {
      plan.photos = [box(32, 180, 540, 570), box(360, 740, 500, 410)];
      plan.captions[1] = caption(45, 800, 285, 335, -1, 1);
    }
  }
  if (count === 1) plan.photos = [box(32, 285, 820, 865)];
  if (variation.mirror) {
    const flip = b => ({...b,x:PAGE.width-b.x-b.w,...('angle' in b?{angle:-b.angle}:{})});
    plan.photos=plan.photos.map(flip);plan.captions=plan.captions.map(flip);plan.title=flip(plan.title);
  }
  return plan;
}
export function smartAperture(photo, slot, border, footer) {
  const faces = photo.faces ?? [], sourceRatio = photo.width / photo.height;
  // Leave a small margin for browser subpixel rounding of the 2.2 hard limit.
  const maxAspect = 2.18;
  let ratio = Math.max(1 / maxAspect, Math.min(maxAspect,
    (slot.w - 2 * border) / (slot.h - border - footer)));
  if (faces.length) {
    const span = axis => Math.max(...faces.map(f => f[axis] + f[axis + 2])) - Math.min(...faces.map(f => f[axis]));
    const minRatio = Math.max(1 / maxAspect, sourceRatio * Math.min(1, span(0) + .05));
    const maxRatio = Math.min(maxAspect, sourceRatio / Math.min(1, span(1) + .05));
    if (minRatio > maxRatio) throw Error('Source faces cannot fit the aspect guard without cropping; choose another photo');
    ratio = Math.max(minRatio, Math.min(ratio, maxRatio));
  }
  const w = Math.min(slot.w - border * 2, (slot.h - border - footer) * ratio), h = w / ratio;
  const scale = Math.max(w / photo.width, h / photo.height), vw = w / scale / photo.width, vh = h / scale / photo.height;
  const center = axis => faces.length ? faces.reduce((sum, f) => sum + f[axis] + f[axis + 2] / 2, 0) / faces.length : .5;
  const offset = (axis, visible) => {
    let value = Math.max(0, Math.min(1 - visible, center(axis) - visible / 2));
    if (faces.length) value = Math.max(Math.max(...faces.map(f => f[axis] + f[axis + 2])) - visible, Math.min(value, Math.min(...faces.map(f => f[axis]))));
    return visible < .999999 ? value / (1 - visible) * 100 : 50;
  };
  return { w, h, position: `${offset(0, vw)}% ${offset(1, vh)}%` };
}

export function sentenceSegments(text, pockets = []) {
  if (!text) return [];
  const capacity = pockets.map((p, i) => {
    const padding = p.carrierMode && p.carrierMode !== 'bare' ? 28 : 0;
    return Math.max(1, (p.w-padding)*(p.h-padding)/((i ? 26 : 28)**2));
  });
  const fraction = capacity.length === 2 ? capacity[0]/(capacity[0]+capacity[1]) : .5;
  const target = text.length*fraction;
  // Prefer sentence endings regardless of their distance from the capacity target.
  const endings = [...text.matchAll(/[。！？；][」』”’）)]*/gu)].map(m => m.index+m[0].length);
  let possible = endings.filter(end => end < text.length);
  if (!possible.length) {
    // A single sentence may span two pockets; preserve all punctuation and text.
    possible = [...text.matchAll(/[，,]/gu)].map(m => m.index+1).filter(end => end < text.length);
  }
  if (!possible.length) return [text];
  possible.sort((a, b) => Math.abs(a-target)-Math.abs(b-target));
  const cut = possible[0];
  return [text.slice(0, cut), text.slice(cut)];
}
export function handwritingLines(text, width = 10) {
  const lines = [], opening = '「『（《〈【', closing = '。，、！？：；」』）》】…';
  const chars = Array.from(text);
  for (let start = 0; start < chars.length;) {
    let end = Math.min(start+width, chars.length);
    while (end < chars.length && closing.includes(chars[end])) end++;
    if (end < chars.length && opening.includes(chars[end-1])) end--;
    lines.push(chars.slice(start, end).join('')); start = end;
  }
  return lines;
}

/** Low-saturation paper palettes retain the original theme's ink contrast. */
export const PALETTES={
 warm_paper:['#d2c0a0','#cec0ac','#c6c1a7'],dark_chalkboard:['#213b34','#273c40','#37372e'],
 blur_cinema:['#202427','#252126','#232a28'],sunny_calendar:['#eab64b','#d8bd78','#d9ad7d'],
 bw_editorial:['#151413','#1c1c1c','#211f1d'],sky_bleed:['#a9c9d6','#b4cbd0','#c1cdd0'],
};
export function themeTokens(theme,variant=0){return {...THEMES[theme],paper:PALETTES[theme][Math.abs(Number(variant)||0)%3]};}
export function variationSignature(theme,carrier,mirror=false,paletteVariant=0){return `${theme}:${carrier}:${mirror?1:0}:${paletteVariant}`;}

/** Explicit context is remembered; no weather, objects or expressions are inferred. */
export function directorCopy(intent='') {
 const text=intent.trim();
 if(/老朋友|老友|朋友/.test(text))return {title:/老朋友|老友/.test(text)?'Old Friends':'Friends',diary:`和${/老朋友|老友/.test(text)?'老朋友':'朋友'}出来走走，${/累/.test(text)?(/开心|快乐|高兴/.test(text)?'开心也有点累':'虽然有点累，还是想把片段收好'):'按自己的节奏相处'}。把今天喜欢的片段收好，下次见面接着聊。`};
 if(/一个人|独处|安静|电影|雨天/.test(text))return {title:'Slow Day',diary:`${/雨天/.test(text)?'雨天':'今天'}，留一点${/一个人|独处/.test(text)?'一个人的时间':'自己的时间'}，${/电影/.test(text)?'看一场电影':'慢慢待一会儿'}。不赶时间，安静地把这些片段收起来。`};
 if(/累/.test(text))return {title:'Good Tired',diary:'累是真的，也想给自己留一点时间。把喜欢的片段收好，剩下的事等休息好了再说。'};
 return {title:/周末/.test(text)?'Weekend':'Daily',diary:text?`这次想记住的是：${text.replace(/[，,。！？；]+$/u,'')}。这一页先收好，之后再慢慢翻看。`:'把今天喜欢的画面留在这里。没有给每张图安排很大的意义，只是看到的时候，想把它们收在一起。'};
}

/** Balanced pages use five as the preferred capacity; never an orphan tail. */
export function balancedPages(items){
 const ordered=items.map((item,index)=>({item,index,time:Date.parse(item?.capturedAt??item?.captureTime??'')}));
 const dated=ordered.filter(x=>Number.isFinite(x.time)).sort((a,b)=>a.time-b.time||a.index-b.index);
 let next=0;for(let i=0;i<ordered.length;i++)if(Number.isFinite(ordered[i].time))ordered[i]=dated[next++];
 const count=items.length<=6?1:Math.ceil(items.length/5),base=Math.floor(items.length/count),extra=items.length%count;
 let offset=0;return Array.from({length:count},(_,i)=>{const size=base+(i<extra?1:0),part=ordered.slice(offset,offset+size).map(x=>x.item);offset+=size;return part;});
}

/** Minimal bounds-checked JPEG EXIF date reader; no location/device identifiers. */
export function readExifCaptureTime(buffer){
 try{
  const view=new DataView(buffer);if(view.getUint16(0)!==0xffd8)return undefined;
  let offset=2;
  while(offset+4<view.byteLength){
   const marker=view.getUint16(offset),length=view.getUint16(offset+2);if(length<2)break;
   if(marker===0xffe1&&view.getUint32(offset+4)===0x45786966){
    const base=offset+10,little=view.getUint16(base)===0x4949;
    const read=pos=>view.getUint32(pos,little);
    const scan=(position,depth=0)=>{if(depth>2)return undefined;const count=view.getUint16(position,little);
     for(let i=0;i<count;i++){const entry=position+2+i*12,tag=view.getUint16(entry,little),size=read(entry+4),ptr=read(entry+8);
      if(tag===0x8769){const nested=scan(base+ptr,depth+1);if(nested)return nested;}
      if([0x9003,0x9004,0x132].includes(tag)&&size>=19){const bytes=new Uint8Array(buffer,base+ptr,19),text=String.fromCharCode(...bytes);if(/^\d{4}:\d{2}:\d{2} /.test(text))return text.replace(/^(\d{4}):(\d{2}):(\d{2}) /,'$1-$2-$3T');}
     }return undefined;};
    return scan(base+read(base+4));
   }offset+=2+length;
  }
 }catch{return undefined;}return undefined;
}
