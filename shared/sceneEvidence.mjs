export function topScenePredictions(logits, labels) {
 const maximum=Math.max(...logits);
 const weights=Array.from(logits,score=>Math.exp(score-maximum));
 const total=weights.reduce((sum,value)=>sum+value,0);
 return weights.map((value,i)=>({label:labels[i],probability:value/total}))
  .sort((a,b)=>b.probability-a.probability).slice(0,5);
}
export function sceneObservations(top, faces, cues, catalog) {
 const observations=[];
 for(const [id,concept] of Object.entries(catalog)){
  const matched=top.filter(prediction=>concept.classes.includes(prediction.label));
  if(!matched.length)continue;
  const probability=matched.reduce((sum,row)=>sum+row.probability,0);
  const corroborated=id==='coast'&&cues.upperBlue>.16||id==='green'&&cues.green>.22;
  if(probability>=(corroborated?.40:.48)&&matched[0].probability>=.18&&
    (matched[0]===top[0]||probability>=.56)&&cues.brightness>.12&&cues.brightness<.97){
   if(id==='graduation'&&!faces)continue;
   observations.push({id,label:concept.label,confidence:probability,source:'scene_tagger'});
  }
 }
 if(faces>=4)observations.push({id:'group',label:catalog.group.label,confidence:null,source:'yunet',faces});
 return observations.sort((a,b)=>(b.id==='graduation'?2:b.confidence??.9)-(a.id==='graduation'?2:a.confidence??.9));
}
export function albumObservations(photos) {
 const best=new Map();
 for(const photo of photos)for(const row of photo.observations){
  const prior=best.get(row.id);
  best.set(row.id,{...(prior&&(prior.confidence??.9)>(row.confidence??.9)?prior:row),support:(prior?.support??0)+1});
 }
 return [...best.values()].sort((a,b)=>{
  const rank=row=>row.id==='graduation'?2:(row.confidence??.9)+Math.min(2,row.support-1)*.075;
  return rank(b)-rank(a);
 }).slice(0,3);
}
