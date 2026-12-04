/* Cache the application shell and sealed-derived local inference assets. API, room photos and private outputs stay uncached. */
const CACHE='shiye-v6-device-729232e47047';
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const response=await fetch('/offline-assets.json',{cache:'no-store'});if(!response.ok)throw Error('Offline asset manifest unavailable');
 const files=await response.json();const cache=await caches.open(CACHE);await cache.addAll(files);await self.skipWaiting();
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{for(const key of await caches.keys())if(key.startsWith('shiye-')&&key!==CACHE)await caches.delete(key);await self.clients.claim();})()));
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return;
 if(request.mode==='navigate'){event.respondWith(fetch(request).catch(()=>caches.match('/index.html')));return;}
 event.respondWith(caches.match(request).then(hit=>hit||fetch(request)));
});
