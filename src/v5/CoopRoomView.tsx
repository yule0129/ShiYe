import {useCallback,useEffect,useState} from 'react';
interface Page {imageUrl:string;theme:string;carrierMode:string;report:{faceOcclusionRate:number;minLowerDecileContrast:number}}
export interface Room {roomCode:string;title:string;joinUrl:string;qrSvg:string;members:string[];photos:{id:string;memberName:string;thumbnailUrl:string}[];revision:number;generatedFromRevision?:number;result?:{pages:Page[];sourcePhotoCount:number}|null}
export function CoopRoomView({code,onRoom,active=true}:{code:string;active?:boolean;onRoom?:(room:Room)=>void}){
 const [room,setRoom]=useState<Room>(),[name,setName]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const refresh=useCallback(async()=>{try{const r=await fetch('/api/rooms/'+encodeURIComponent(code));const data=await r.json();if(!r.ok)throw Error(data.error);setRoom(data);onRoom?.(data);}catch(e){setError(e instanceof Error?e.message:'房间暂时无法连接');}},[code,onRoom]);
 useEffect(()=>{if(!active)return;void refresh();const id=setInterval(()=>void refresh(),2500);return()=>clearInterval(id);},[refresh,active]);
 async function upload(files:FileList|null){
  if(!files?.length)return;if(!name.trim()){setError('请先填写昵称');return;}setBusy(true);setError('');
  try{
   const photos=await Promise.all(Array.from(files).slice(0,6).map(file=>new Promise<{imageBase64:string}>((resolve,reject)=>{if(file.size>14*1024*1024){reject(Error('请选择小于 14MB 的照片'));return;}const reader=new FileReader();reader.onload=()=>resolve({imageBase64:String(reader.result)});reader.onerror=()=>reject(Error('照片读取失败'));reader.readAsDataURL(file);})));window.dispatchEvent(new CustomEvent('shiye-workspace-photos',{detail:{photos:photos.map(p=>p.imageBase64)}}));const r=await fetch(`/api/rooms/${code}/photos`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({memberName:name,photos})});const data=await r.json();if(!r.ok)throw Error(data.error);setRoom(data);
  }catch(e){setError(e instanceof Error?e.message:'上传失败');}finally{setBusy(false);}
 }
 async function generate(){setBusy(true);setError('');try{const r=await fetch(`/api/rooms/${code}/generate`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({carrierMode:'auto'})});const data=await r.json();if(!r.ok)throw Error(data.error);setRoom(data);}catch(e){setError(e instanceof Error?e.message:'合编失败');}finally{setBusy(false);}}
 async function save(url:string){try{const response=await fetch(url);if(!response.ok)throw Error('图片暂时无法下载');const blob=await response.blob(),object=URL.createObjectURL(blob),a=document.createElement('a');a.href=object;a.download='拾页-好友共享手账.png';a.click();setTimeout(()=>URL.revokeObjectURL(object),1000);}catch(e){setError(e instanceof Error?e.message:'保存失败');}}
 return <section className="v5-room-view"><h1>{room?.title??'好友的手账房间'}</h1><p>口令 <strong>{code}</strong> · {room?.members.length??0} 位好友 · {room?.photos.length??0}/20 张照片</p><input aria-label="你的昵称" placeholder="你的昵称" maxLength={32} value={name} onChange={e=>setName(e.target.value)}/><label className="v5-action v5-file">拍照 / 选相册上传<input data-room-files type="file" accept="image/*" multiple disabled={busy} onChange={e=>void upload(e.target.files)}/></label>
  <p className="v5-room-members">{room?.members.join(' · ')}</p><div className="v5-room-photos">{room?.photos.map(p=><figure key={p.id}><img src={p.thumbnailUrl} alt={`${p.memberName} 上传的照片`}/><figcaption>{p.memberName}</figcaption></figure>)}</div>
  <button className="v5-action" disabled={busy||(room?.photos.length??0)<3} onClick={()=>void generate()}>{busy?'正在本地合编…':'合编多人手账'}</button>
  {error&&<p role="alert">{error}</p>}{room?.result&&room.generatedFromRevision!==room.revision&&<p>有新照片加入，当前手账基于 {room.result.sourcePhotoCount} 张照片，可再次合编。</p>}{room?.result?.pages.map((page,i)=><div key={page.imageUrl} className="v5-room-result"><img data-room-result src={page.imageUrl} alt={`共享手账第 ${i+1} 页`}/><p>{page.theme} · 人脸遮挡 {(page.report.faceOcclusionRate*100).toFixed(1)}% · 对比度 {page.report.minLowerDecileContrast.toFixed(1)}:1</p><button className="v5-action" onClick={()=>void save(page.imageUrl)}>保存高清 PNG</button></div>)}
 </section>;
}
