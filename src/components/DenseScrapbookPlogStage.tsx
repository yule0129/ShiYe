import React, { useId } from 'react';
import { PhotoItem } from '../types/shiye';

export const plogStyles = {
  denim_cloud: '丹宁手绘',
  kraft_torn: '牛皮纸手账',
  editorial_magazine: '留白杂志',
  film_polaroid: '暗房胶片',
  dopamine_collage: '糖果剪贴',
} as const;

export type PlogStyle = keyof typeof plogStyles;
export type PlogBox = [number, number, number, number];
type Point = [number, number];
type Dimension = 'composition' | 'color' | 'typography' | 'story';

interface PlogFrame {
  id: string;
  role: string;
  box: PlogBox;
  image: PlogBox;
  label: string;
  labelBox?: PlogBox;
  physicalShadow?: {box:PlogBox;url:string};
  edgeHighlight?: boolean;
  labelPoint: Point;
  labelSize: number;
  labelInk: string;
  fill: string;
  memberColor: string;
  rotation: number;
  radius: number;
  shape: 'rect' | 'rounded' | 'circle';
  cutoutUrl?: string;
  cutoutBox?: PlogBox;
  circle?: [number, number, number];
}

interface PlogText {
  box: PlogBox;
  text: string;
  lines: string[];
  size: number;
  padding: number;
  lineHeight: number;
  kind: string;
  field: string | null;
  fill: string;
  ink: string;
  heavy: boolean;
  serif: boolean;
  bare?: boolean;
  fontFamily?: string;
  rotation?: number;
  baselines?: number[];
  highlight?: boolean;
  vertical?: boolean;
  carrierPoints?: Point[];
  carrier: 'cloud' | 'torn' | 'rule' | 'film' | 'candy';
}

export interface PlogCandidate {
  id: string;
  style: PlogStyle;
  family: 'radial' | 'offset' | 'editorial' | 'diptych';
  skeleton?: string;
  densityPolicy?: {name:string;target:[number,number]};
  userIntent?: string;
  material?: {schema:number;backgroundUrl:string;tapes:Array<{box:PlogBox;url:string}>;brushes:Array<{box:PlogBox;url:string}>};
  width: number;
  height: number;
  palette: Record<'paper' | 'note' | 'ink' | 'paperInk' | 'accent' | 'frame', string>;
  photos: PlogFrame[];
  texts: PlogText[];
  links: Array<{ kind?:string;field?:string;highlight?:boolean;fontFamily?:string;fromId: string; toId: string; points: Point[]; path: string; label: string; confidence: number; box: PlogBox | null; fill: string; ink: string }>;
  stickers: Array<{ box: PlogBox; points: Point[]; color: string }>;
  doodles?: Array<{points:Point[];color:string;width:number}>;
  protectedBoxes: PlogBox[];
  scores: {
    total: number;
    objective: number;
    critic: number | null;
    dimensions: Record<Dimension, number>;
    whitespaceRate: number;
    faceOcclusionRate: number;
    minimumContrast: number;
    detectedFaceCount: number;
    textDensity: number;
    usefulOverlapCount: number;
    journalPrior?: { photoCoverageRate: number; centralPhotoCoverageRate: number };
  };
}

export interface PlogResponse {
  candidates: PlogCandidate[];
  styleCandidates: PlogCandidate[];
}

export const plogFamilies: Record<PlogCandidate['family'], string> = {
  radial: '居中放射',
  offset: '左右错落',
  editorial: '杂志分栏',
  diptych: '双联叙事',
};

function compositionName(layout: PlogCandidate) {
  const names: Record<string, string> = {
    hero_upper_left_fan: '主图扇形叠角', diagonal_paper_stack: '斜排相纸叠层',
    asymmetric_editorial: '非对称主图', film_time_strips: '胶片时间流',
    radial_diecut_cluster: '放射模切拼贴',
  };
  return names[layout.skeleton ?? ''] ?? plogFamilies[layout.family];
}

function rect([x, y, width, height]: PlogBox) {
  return { x, y, width, height };
}

function points(data: Point[]) {
  return data.map(([x, y]) => `${x},${y}`).join(' ');
}

function TextCarrier({text}:{text:PlogText;accent:string;radius:number}) {
 if(!text.highlight)return null;const [x,y,w,h]=text.box;
 return <path d={`M${x+2} ${y+h*.52}L${x+w*.45} ${y+h*.48}L${x+w-2} ${y+h*.50}`} stroke={text.fill} strokeWidth={h*.92} strokeLinecap="butt" fill="none" opacity={.98}/>;
}
const textFont=(family?:string)=>family==='cute'?'"ShiYe Cute", "ShiYe WenKai", cursive':family==='longcang'?'"ShiYe LongCang", "ShiYe Brush", cursive':family==='brush'?'"ShiYe Brush", "ShiYe WenKai", serif':family==='script'?'"ShiYe Script", cursive':family==='serif'?'"Songti SC", serif':serif;

export function PlogScorePanel({ layout }: { layout: PlogCandidate }) {
  const s = layout.scores;
  const dimensions: Array<[Dimension, string, number]> = [
    ['composition', '拼贴与破框', 30], ['color', '涂鸦与色彩', 20],
    ['typography', '文字与密度', 30], ['story', '多人叙事', 20],
  ];
  const pct = (value: number) => `${(value*100).toFixed(1)}%`;
  return (
    <section aria-label="当前候选的评分" aria-live="polite" className="mt-5 border-t border-stone-300 px-1 pt-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-stone-900">候选评分</h2>
          <p className="mt-1 text-xs text-stone-600">{plogStyles[layout.style]} · {compositionName(layout)}</p>
        </div>
        <p data-testid="plog-score" className="font-mono text-2xl font-semibold tabular-nums text-stone-900">
          {s.total.toFixed(1)} <span className="text-xs font-normal text-stone-600">/ 100</span>
        </p>
      </div>
      <dl className="my-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-4">
        {dimensions.map(([key, name, max]) => (
          <div key={key} className="min-w-0 border-l border-stone-300 pl-3">
            <dt className="text-xs text-stone-600">{name}</dt>
            <dd className="mt-0.5 font-mono text-sm text-stone-900">{s.dimensions[key].toFixed(1)} / {max}</dd>
          </div>
        ))}
      </dl>
      <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs leading-relaxed text-stone-600">
        <span>留白 {pct(s.whitespaceRate)}</span>
        <span>人脸保护区遮挡 {pct(s.faceOcclusionRate)}</span>
        <span>文字行占比 {pct(s.textDensity)}</span>
        {s.journalPrior && <><span>全页照片 {pct(s.journalPrior.photoCoverageRate)}</span><span>中心覆盖 {pct(s.journalPrior.centralPhotoCoverageRate)}</span></>}
        <span>有效叠放 {s.usefulOverlapCount} 处</span>
        <span>最低对比度 {s.minimumContrast.toFixed(2)}:1</span>
        <span>白盒 {s.objective.toFixed(1)}</span>
        <span>{s.critic === null ? '偏好模型未加载' : `偏好相对分 ${s.critic.toFixed(1)}`}</span>
      </p>
    </section>
  );
}

interface Props {
  layout: PlogCandidate;
  photos: PhotoItem[];
  selectedPhotoId: string | null;
  onSelectPhoto: (photo: PhotoItem) => void;
  onEditText: (field: string, value: string,box?:PlogBox) => void;
  toneHarmonize?: boolean;
  privacyFaces?: Array<{photoId:string;box:PlogBox;trackId?:string}>;
}

const serif = '"ShiYe WenKai", "Kaiti SC", "STKaiti", "LXGW WenKai", "KaiTi", serif';

export function DenseScrapbookPlogStage({ layout, photos, selectedPhotoId, onSelectPhoto, onEditText, toneHarmonize, privacyFaces=[] }: Props) {
  const patternId = useId();
  const { palette, style } = layout;
  const color=style==='denim_cloud'?palette.paper:palette.accent;
  const warm=(parseInt(color.slice(1,3),16)-parseInt(color.slice(5,7),16))/255;
  const toneFilter=`saturate(.9) contrast(.98) brightness(1.015) sepia(${.025+Math.abs(warm)*.14}) hue-rotate(${warm*4}deg)`;
  const patternSize = style === 'denim_cloud' ? [18, 12] :
    style === 'kraft_torn' ? [53, 47] : style === 'dopamine_collage' ? [34, 34] : null;
  return (
    <svg
      className="block w-full"
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      aria-label={`Plog · ${plogStyles[style]} · ${compositionName(layout)}`}
      data-layout-id={layout.id} data-layout-density={layout.densityPolicy?.name}
    >
      {!layout.material && patternSize && <defs>
        <pattern id={patternId} width={patternSize[0]} height={patternSize[1]} patternUnits="userSpaceOnUse">
          {style === 'denim_cloud' && <path d="M8 8h5" stroke={palette.accent} strokeOpacity=".12" />}
          {style === 'kraft_torn' && <path d="M9 10h3m27 12h3m-17 17h4" stroke={palette.accent} strokeOpacity=".12" />}
          {style === 'dopamine_collage' && <rect x={10} y={10} width={5} height={5} fill={palette.accent} opacity=".31" />}
        </pattern>
      </defs>}
      <rect width={layout.width} height={layout.height} fill={palette.paper} />
      {layout.material && <image href={layout.material.backgroundUrl} width={layout.width} height={layout.height} preserveAspectRatio="none"/>}
      {!layout.material && patternSize && <rect width={layout.width} height={layout.height} fill={`url(#${patternId})`} />}
      {!layout.material && style === 'editorial_magazine' && [22, layout.width-23].map(x => (
        <path key={x} d={`M${x} 0v${layout.height}`} stroke={palette.accent} strokeOpacity=".31" />
      ))}
      {!layout.material && style === 'film_polaroid' && Array.from({ length: Math.max(0, Math.ceil((layout.height-30)/39)) }, (_, i) => (
        <g key={i} fill={palette.accent} opacity=".31">
          <rect x={11} y={13+i*39} width={9} height={17} />
          <rect x={layout.width-20} y={13+i*39} width={9} height={17} />
        </g>
      ))}
      {!layout.material && style==='kraft_torn' && <polygon fill="#f7f0dc" points={[
        ...Array.from({length:53},(_,i)=>`${24+i*13},${17+(i%2)*5}`),
        ...Array.from({length:71},(_,i)=>`${layout.width-24},${22+i*13}`),
        ...Array.from({length:53},(_,i)=>`${layout.width-24-i*13},${layout.height-18-(i%2)*5}`),
        ...Array.from({length:71},(_,i)=>`24,${layout.height-22-i*13}`),
      ].join(' ')}/>}
      <defs><filter id={`${patternId}-cutout-shadow`} x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="2" dy="5" stdDeviation="4" floodOpacity=".18"/></filter></defs>
      {layout.photos.map((frame, index) => {
        const photo = photos.find(item => item.id === frame.id);
        if (!photo) return null;
        const select = () => onSelectPhoto(photo);
        const selected = selectedPhotoId === frame.id;
        const [x, y, width, height] = frame.box;
        const clipId = `${patternId}-photo-${index}`;
        const labelBackground = { x: x+5, y: frame.labelPoint[1]-5, width: width-10,
          height: Math.min(height, frame.labelSize+11), rx: 8 };
        const pivot = `rotate(${frame.rotation}, ${x+width/2}, ${y+height/2})`;
        return (
          <g key={frame.id} transform={pivot} data-photo-id={frame.id} role="button" tabIndex={0} aria-label={photo.title || frame.label} aria-pressed={selected}
            className="cursor-pointer outline-none focus-visible:[&>rect:first-child]:stroke-stone-900"
            onClick={e => { e.stopPropagation(); select(); }}
            onKeyDown={e => {
              if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(); }
            }}>
            {frame.physicalShadow && <image {...rect(frame.physicalShadow.box)} href={frame.physicalShadow.url} pointerEvents="none"/>}
            <defs>
              <clipPath id={clipId} clipPathUnits="userSpaceOnUse">
                {frame.shape === 'circle' && frame.circle
                  ? <circle cx={frame.circle[0]} cy={frame.circle[1]} r={frame.circle[2]} />
                  : <rect {...rect(frame.box)} rx={frame.radius} />}
              </clipPath>
            </defs>
            {!frame.cutoutUrl && (frame.shape === 'circle' && frame.circle
              ? <>
                  <circle cx={frame.circle[0]} cy={frame.circle[1]} r={frame.circle[2]} fill={frame.fill}
                    stroke={selected ? frame.memberColor : 'none'} strokeWidth={2} />
                  <rect {...labelBackground} fill={frame.fill} />
                </>
              : <rect {...rect(frame.box)} rx={frame.radius} fill={frame.fill}
                  stroke={selected ? frame.memberColor : 'none'} strokeWidth={2} />)}
            <image data-photo-image data-tone-photo style={toneHarmonize?{filter:toneFilter}:undefined} filter={!frame.physicalShadow && frame.cutoutUrl?`url(#${patternId}-cutout-shadow)`:undefined} href={frame.cutoutUrl ?? photo.url} {...rect(frame.cutoutUrl ? (frame.cutoutBox ?? frame.image) : frame.image)} preserveAspectRatio="none" clipPath={`url(#${clipId})`} />
            {toneHarmonize && !frame.cutoutUrl && <rect {...rect(frame.box)} fill={palette.accent} opacity={.035} clipPath={`url(#${clipId})`} pointerEvents="none"/>}
            {frame.edgeHighlight && <path d={`M${x} ${y+height}V${y}H${x+width} M${x+width-14} ${y+height}q12 -1 14 -5`} fill="none" stroke="#fffdf1" strokeOpacity={.55} strokeWidth={1} pointerEvents="none"/>}
            {privacyFaces.filter(f=>f.photoId===frame.id).map((face,j)=>{
              const [fx,fy,fw,fh]=face.box;const [ix,iy,iw,ih]=frame.image;const cx=ix+(fx+fw/2)*iw,cy=iy+(fy+fh/2)*ih;const rx=Math.max(8,fw*iw*.72),ry=Math.max(8,fh*ih*.70);
              const cloud=style==='denim_cloud',sun=style==='kraft_torn',star=style==='dopamine_collage';
              const blob=cloud?`M${cx-rx} ${cy+ry*.7}Q${cx-rx*1.35} ${cy-ry*.3} ${cx-rx*.65} ${cy-ry*.45}Q${cx-rx*.55} ${cy-ry*1.5} ${cx+rx*.05} ${cy-ry*.95}Q${cx+rx*.9} ${cy-ry*1.4} ${cx+rx} ${cy-ry*.2}Q${cx+rx*1.5} ${cy+ry*.5} ${cx+rx*.7} ${cy+ry*.9}Z`:'';
              const starPoints=Array.from({length:12},(_,k)=>{const angle=k*Math.PI/6-Math.PI/2;const scale=k%2?.82:1.18;return `${cx+Math.cos(angle)*rx*scale},${cy+Math.sin(angle)*ry*scale}`;}).join(' ');
              return <g key={`privacy-${j}`} data-privacy-sticker={face.trackId??'unassigned'} data-privacy-style={style} pointerEvents="none">
                {sun && Array.from({length:10},(_,k)=>{const a=k*Math.PI/5;return <path key={k} d={`M${cx+Math.cos(a)*rx*1.05} ${cy+Math.sin(a)*ry*1.05}l${Math.cos(a)*rx*.24} ${Math.sin(a)*ry*.24}`} stroke="#e5ae53" strokeWidth={3} strokeLinecap="round"/>;})}
                {cloud?<path d={blob} fill="#fff9e8" stroke="#9ebbd6" strokeWidth={2}/>:star?<polygon points={starPoints} fill="#ffcf91" stroke="#fff8e6" strokeWidth={3}/>:<ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill={style==='editorial_magazine'?'#f3e8d4':style==='film_polaroid'?'#f5df9e':'#ffe08a'} stroke="#fff8e6" strokeWidth={3}/>}
                <path d={`M${cx-rx*.4} ${cy-ry*.1}l2 -1 M${cx+rx*.35} ${cy-ry*.1}l2 1 M${cx-rx*.28} ${cy+ry*.28}q${rx*.28} ${ry*.25} ${rx*.56} 0`} fill="none" stroke="#614326" strokeWidth={Math.max(1,rx*.06)} strokeLinecap="round"/>
              </g>;
            })}
            {frame.label && <>{frame.labelBox && <rect {...rect(frame.labelBox)} fill={frame.fill}/>}<rect x={frame.labelPoint[0]-10} y={frame.labelPoint[1]+5} width={5} height={5} fill={frame.memberColor} />
            <text x={frame.labelPoint[0]} y={frame.labelPoint[1]+frame.labelSize*.86}
              fontSize={frame.labelSize} fontFamily={serif} fontWeight={600} fill={frame.labelInk}>
              {frame.label}
            </text></>}
          </g>
        );
      })}
      {layout.texts.filter((item,i,all)=>all.findIndex(t=>t.text.replace(/\s/g,'')===item.text.replace(/\s/g,''))===i).map((item, i) => {
        const field = item.field;
        const open = () => { if (field) onEditText(field, item.text,item.box); };
        return (
          <g key={field ?? i} data-note-id={field ?? undefined} data-note-kind={item.kind} transform={item.rotation?`rotate(${item.rotation},${item.box[0]+item.box[2]/2},${item.box[1]+item.box[3]/2})`:undefined} role={field ? 'button' : undefined} tabIndex={field ? 0 : undefined}
            aria-label={field ? `编辑${item.kind === 'title' ? '标题' : item.kind === 'subtitle' ? '副标题' : '照片文案'}` : undefined}
            className={field ? 'cursor-text' : undefined}
            onClick={field ? e => { e.stopPropagation(); open(); } : undefined}
            onKeyDown={field ? e => {
              if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); }
            } : undefined}>
            <TextCarrier text={item} accent={palette.accent} radius={16} />
            <text fontFamily={textFont(item.fontFamily)} fontSize={item.size} fontWeight={item.heavy ? 600 : 400} fill={item.ink}>
              {item.lines.map((line, j) => (
                <tspan key={j} x={item.box[0]+item.padding}
                  y={item.box[1]+item.padding+(item.baselines?.[j]??item.size*.86)+j*item.lineHeight}>{line}</tspan>
              ))}
            </text>
          </g>
        );
      })}
      {!layout.material && layout.stickers.map((mark, i) => <polygon key={i} fill={mark.color} points={points(mark.points)} aria-hidden />)}
      {!layout.material && layout.doodles?.map((d,i)=><polyline key={`doodle-${i}`} points={points(d.points)} fill="none" stroke={d.color} strokeWidth={d.width} strokeLinecap="round" strokeLinejoin="round"/>) }
      {layout.material?.tapes.map((a,i)=><image key={`tape-${i}`} {...rect(a.box)} href={a.url} style={{mixBlendMode:'multiply'}} pointerEvents="none"/>)}
      {layout.material?.brushes.map((a,i)=><image key={`brush-${i}`} {...rect(a.box)} href={a.url} pointerEvents="none"/>)}
      {layout.links.filter((link,i,all)=>all.findIndex(l=>l.label===link.label)===i).map(link => {
        const start = link.points[0], finish = link.points[link.points.length-1];
        return <g key={link.fromId+link.toId} data-link-photos={`${link.fromId} ${link.toId}`} role="button" tabIndex={0} onClick={e=>{e.stopPropagation();if(link.field)onEditText(link.field,link.label,link.box??undefined);}} onKeyDown={e=>{if(link.field&&(e.key==='Enter'||e.key===' ')){e.preventDefault();onEditText(link.field,link.label,link.box??undefined);}}} aria-label={link.label}>
          <path d={link.path} fill="none" stroke={palette.accent} strokeWidth={2} strokeDasharray="6 5" strokeLinecap="round" />
          {[start, finish].map(([x,y], i) => <circle key={i} cx={x} cy={y} r={3} fill={palette.accent} />)}
          {link.box && <g>
            {link.highlight && <path d={`M${link.box[0]+2} ${link.box[1]+link.box[3]*.482}L${link.box[0]+link.box[2]-2} ${link.box[1]+link.box[3]*.48}`} stroke={link.fill} strokeWidth={link.box[3]*.92} fill="none"/>}
            <text x={link.box[0]+link.box[2]/2} y={link.box[1]+link.box[3]/2}
              dominantBaseline="central" textAnchor="middle" fontFamily={textFont(link.fontFamily??'brush')}
              fontSize={14} fontWeight={600} fill={link.ink}>{link.label}</text>
          </g>}
        </g>;
      })}
    </svg>
  );
}
