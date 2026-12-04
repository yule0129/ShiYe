/** Fact-bound copy shared by local Python routing and the offline browser. */
import catalog from './sceneConcepts.mjs';
export const ROBOTIC=['这页共','日期记作','按加入顺序排列','依加入顺序排列，完整留下','偏暖的颜色贯穿这','细节也留下'];
export const roboticHits=text=>ROBOTIC.filter(word=>text.includes(word));
const quiet={title:'Still · 片刻',lead:'有的画面只要多看一眼，就想留得久一点。',body:'留一点空白，照片自己就能开口。',notes:['多看一眼','留一点空白']};
function daypart(timeSpan){
 const hour=Number(timeSpan.slice(0,2));
 if(!timeSpan||!Number.isInteger(hour))return '';
 return hour>=5&&hour<9?'清晨':hour>=12&&hour<16?'午后':hour>=16&&hour<19?'傍晚':hour>=19||hour<5?'夜晚':'';
}
export const CLICHES=['把喜欢的片段收好','不必急着给它们排出轻重','留给下一次见面','不用每一张都配上一个很大的故事','不替没拍到的事情编故事','下次见面接着聊','这一页先收好'];
export const FRONTAL=['合照','看镜头','微笑','笑脸','笑容','表情','正脸','面对镜头','镜头前','笑了','笑得','合影','这张都在笑'];
export const clicheHits=text=>CLICHES.filter(word=>text.includes(word));
const unique=items=>[...new Set(items.filter(Boolean))];
const clean=text=>text.replace(/^[，,。！？；\s]+|[，,。！？；\s]+$/gu,'');
function boundedClauses(clauses,limit){const chosen=[];for(const clause of clauses){if(chosen.join('，').length+clause.length+1<=limit)chosen.push(clause);}return chosen;}
export function structuredCopy({intent='',photoCount=3,evidence={},dateLabel,timeSpan='',pageIndex=0,pageCount=1}={}){
 const now=new Date();dateLabel??=`${now.getFullYear()}.${String(now.getMonth()+1).padStart(2,'0')}.${String(now.getDate()).padStart(2,'0')}`;
 const frontalAllowed=(evidence.totalFaces??0)>=2;
 const disallowedPortrait=word=>frontalAllowed&&['合照','合影','正脸','面对镜头','镜头前'].includes(word)?false:true;
 const usableIntent=roboticHits(intent).length?'':intent;
 const original=unique(usableIntent.split(/[，,。！？；\n]|(?=但)|(?=跟)/u).map(clean));
 const eligible=original.filter(t=>!clicheHits(t).length&&!FRONTAL.some(w=>disallowedPortrait(w)&&t.includes(w)));
 const rejectedClauses=original.filter(t=>!eligible.includes(t));
 const blockSize=Math.max(1,Math.ceil(eligible.length/pageCount));
 const clauses=pageCount>1?(eligible.slice(pageIndex*blockSize,(pageIndex+1)*blockSize).length?eligible.slice(pageIndex*blockSize,(pageIndex+1)*blockSize):eligible):eligible;
 const relationship=usableIntent.match(/老朋友|老友|室友|同学|朋友|家人|一个人/gu)??[];
 const mood=usableIntent.match(/开心且累|开心|累|走断腿|安静|好吃|疲惫|兴奋|雨天|糊图/gu)??[];
 const places=[...usableIntent.matchAll(/(?:去|在|到)([\u4e00-\u9fff]{2,8}?)(?=走|玩|逛|吃|看|拍|，|,|。|但|跟|$)/gu)].map(m=>m[1]);
 const entities=unique([...places,...relationship,...mood]);
 const titleRules=[[/老友|老朋友/,'Old Friends'],[/电影|安静|一个人/,'Slow Day'],[/走断腿|累/,'Good Tired'],[/海|岛|旅行/,'Away'],[/周末/,'Weekend']];
 const visual=catalog[evidence.sceneConcepts?.[0]?.id]??quiet;
 const [visualEnglish]=visual.title.split(' · ');
 const english=titleRules.find(([pattern])=>pattern.test(usableIntent))?.[1]??visualEnglish;
 const chinese=entities.filter(t=>!FRONTAL.some(w=>t.includes(w))).slice(0,1).join(' · ');
 const displayTitle=chinese?`${english} · ${chinese}`:visual.title;
 const rewrite=clause=>clause.replace(/^今天去([\u4e00-\u9fff]{2,8}?)(?=走|玩|逛|吃|看|拍)/u,'$1这一趟').replace(/^但/u,'不过').replace(/^跟/u,'和');
 const fitLead=(limit)=>{
  const parts=boundedClauses(clauses.map(rewrite),limit-1);
  if(parts.length)return clean(parts.join('，'))+'。';
  const part=daypart(timeSpan);
  return part?`${part}的画面里，${visual.lead}`:visual.lead;
 };
 const leadLong=fitLead(41),leadShort=fitLead(32);
 const remaining=clauses.filter(c=>!leadLong.includes(c)&&!leadLong.includes(rewrite(c)));
 const details=boundedClauses(remaining,23);
 const body=details.length?details.join('，')+'。':visual.body;
 const snippets=unique([...clauses.map(t=>t.replace(/^(今天|这次|然后|但|跟|我们|去)+/u,'')),...entities,...visual.notes]);
 const photoCaptions=Array.from({length:Math.min(2,photoCount)},(_,i)=>{
  let text=snippets[i]??visual.notes[i];
  if(text.length>12){const terms=entities.filter(t=>text.includes(t));text=terms.length?terms.join(' · '):text.slice(0,10);}
  if(text.length<4)text+='小记';
  return `${String(i+1).padStart(2,'0')} / ${text.slice(0,12)}`;
 });
 const pageLabel=pageCount>1?`${String(pageIndex+1).padStart(2,'0')}/${String(pageCount).padStart(2,'0')}`:'';
 const metaTags=unique([...places,...relationship,...mood]).filter(t=>!FRONTAL.some(w=>disallowedPortrait(w)&&t.includes(w))).slice(0,3);
 const tags=[...metaTags];
 let metaStrip;do{metaStrip=[dateLabel.slice(5),timeSpan||'当天记录',...tags,`${photoCount}P原片`,pageLabel].filter(Boolean).join('·');if(metaStrip.length<=30||!tags.length)break;tags.pop();}while(true);
 const result={displayTitle,lead:{long:leadLong,short:leadShort},body,photoCaptions,metaTags,metaStrip,pageLabel,dateLabel,timeSpan,
  rejectedClauses,explicitEntities:entities,clicheBlacklistHits:clicheHits([leadLong,leadShort,body,...photoCaptions,metaStrip].join('')).length};
 const count=()=>result.displayTitle.length+result.lead.long.length+result.body.length+result.photoCaptions.join('').length+result.metaStrip.length;
 if(count()>120)result.displayTitle=english;
 if(count()>120)result.body=visual.body;
 if(count()>120)result.photoCaptions=result.photoCaptions.map((text,i)=>`${String(i+1).padStart(2,'0')} / ${text.split(' / ')[1].slice(0,8)}`);
 result.roboticBlacklistHits=roboticHits([result.displayTitle,result.lead.long,result.lead.short,result.body,...result.photoCaptions,result.metaStrip].join('')).length;
 result.textStatistics={totalCharacters:count(),leadLongCharacters:result.lead.long.length,leadShortCharacters:result.lead.short.length,metaStripCharacters:result.metaStrip.length};
 return result;
}

/** Metadata tokens, especially page counters, remain indivisible when wrapped. */
export function metadataLines(text, columns = 24, measure = value => value.length) {
 const lines = []; let current = '';
 for (const token of text.match(/\d{2}\/\d{2}|./gu) ?? []) {
  if (current && measure(current + token) > columns) { lines.push(current); current = token; }
  else current += token;
 }
 if (current) lines.push(current);
 return lines;
}
