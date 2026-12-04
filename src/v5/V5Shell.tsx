import {useEffect,useState} from 'react';
import App from '../App';
import {CraftSheet} from '../components/AppleCraftControls';
import {UserPlus,WifiOff,Ellipsis} from 'lucide-react';
import {OfflineStudio} from './OfflineStudio';
import {CoopRoomView,Room} from './CoopRoomView';
export default function V5Shell(){
 const query=new URLSearchParams(location.search),code=query.get('room');
 const [modeMenu,setModeMenu]=useState(false);
 const [bridge,setBridge]=useState<string[]>([]);const [usedOffline,setUsedOffline]=useState(false);
 const [online,setOnline]=useState<boolean|null>(null),[manual,setManual]=useState(query.get('offline')==='1'),[invite,setInvite]=useState(false),[room,setRoom]=useState<Room>(),[error,setError]=useState('');
 useEffect(()=>{
  let active=true;
  async function probe(){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),1800);try{const r=await fetch('/api/health',{signal:controller.signal,cache:'no-store'});const h=await r.json();if(active)setOnline(navigator.onLine&&r.ok&&h.status==='ok'&&Object.keys(h.models??{}).length===5&&Object.values(h.models??{}).every((v:any)=>v.loaded));}catch{if(active)setOnline(false);}finally{clearTimeout(timer);}}
  void probe();const id=setInterval(()=>{if(navigator.onLine)void probe();},5000);const lost=()=>setOnline(false);window.addEventListener('offline',lost);window.addEventListener('shiye-backend-unavailable',lost);window.addEventListener('online',probe);return()=>{active=false;clearInterval(id);window.removeEventListener('offline',lost);window.removeEventListener('shiye-backend-unavailable',lost);window.removeEventListener('online',probe);};
 },[]);
 const offline=manual||online===false;const localVisible=offline&&(!code||manual);
 useEffect(()=>{if(localVisible)setUsedOffline(true);},[localVisible]);
 useEffect(()=>{const remember=(event:Event)=>setBridge((event as CustomEvent<{photos:string[]}>).detail.photos);window.addEventListener('shiye-workspace-photos',remember);return()=>window.removeEventListener('shiye-workspace-photos',remember);},[]);
 useEffect(()=>{const enter=()=>{setManual(true);const url=new URL(location.href);url.searchParams.set('offline','1');history.replaceState(null,'',url);};window.addEventListener('shiye-enter-offline',enter);return()=>window.removeEventListener('shiye-enter-offline',enter);},[]);
 async function createRoom(){setInvite(true);setError('');if(room)return;try{const r=await fetch('/api/rooms',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:document.querySelector('#workspace h1')?.textContent?.trim()||'今天的同行记'})});const data=await r.json();if(!r.ok)throw Error(data.error);setRoom(data);}catch(e){setError(e instanceof Error?e.message:'房间暂时无法创建');}}
 return <div className="v5-app-shell"><header className="v51-topbar apple-liquid-glass"><a className="v51-brand" href="#workspace">拾页<span className={`v51-status-dot ${offline?'is-offline':''}`} role="status" data-v5-mode title={offline?'本地离线模式':online?'端边协同 · 5 模型就绪':'正在连接本地服务…'}><span className="sr-only">{offline?'本地离线模式':online?'端边协同 · 5 模型就绪':'正在连接本地服务…'}</span></span></a><div id="v51-nav-slot"/><div className="v51-header-actions">{online&&!offline&&!code&&<button aria-label="邀请好友" onClick={()=>void createRoom()}><UserPlus size={19}/></button>}<button className={`v51-desktop-only ${!offline&&!code?'v52-hide':''}`} aria-label={manual?'恢复自动模式':'离线单机'} title={manual?'恢复自动模式':'离线单机'} onClick={()=>{const next=!manual;setManual(next);const url=new URL(location.href);if(next)url.searchParams.set('offline','1');else url.searchParams.delete('offline');history.replaceState(null,'',url);}}>{offline?<WifiOff size={18}/>:<Ellipsis size={20}/>}</button><button className="v51-mobile-only" aria-label="更多" onClick={()=>{if(!offline&&!code)window.dispatchEvent(new Event('shiye-open-tools'));else setModeMenu(true);}}><Ellipsis size={20}/></button></div></header>
  {code?<div hidden={manual}><CoopRoomView code={code} active={!manual}/></div>:<div hidden={offline}><App/></div>}{(localVisible||usedOffline)&&<div hidden={!localVisible}><OfflineStudio initialPhotos={bridge} active={localVisible}/></div>}
  <CraftSheet open={modeMenu} onClose={()=>setModeMenu(false)} title="模式与工具"><div className="v51-tool-grid"><button onClick={()=>{setModeMenu(false);const next=!manual;setManual(next);const url=new URL(location.href);if(next)url.searchParams.set('offline','1');else url.searchParams.delete('offline');history.replaceState(null,'',url);}}><WifiOff size={20}/>{manual?'恢复自动模式':'离线单机'}</button>{!offline&&!code&&<button onClick={()=>{setModeMenu(false);window.dispatchEvent(new Event('shiye-open-tools'));}}><Ellipsis size={20}/>视角与工具</button>}</div></CraftSheet>
  <CraftSheet open={invite} onClose={()=>setInvite(false)} title="邀请好友共创"><p className="v5-network-hint">仅向同一可信局域网好友分享，房间口令即访问权限。</p>{error&&<p role="alert">{error}</p>}{room?<><div data-room-qr className="v5-room-qr" dangerouslySetInnerHTML={{__html:room.qrSvg}}/><p className="v5-room-code">{room.roomCode}</p><p className="v5-join-url">{room.joinUrl}</p>{room.joinUrl.includes('127.0.0.1')&&<p className="v5-network-hint">手机协作请在可信局域网以 SHIYE_HOST=0.0.0.0 启动。</p>}<CoopRoomView code={room.roomCode}/></>:!error&&<p>正在创建本地房间…</p>}</CraftSheet>
 </div>;
}
