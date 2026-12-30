const cache='sem-ciudad-v4'
const assets=['/alert-card.js','/portal.png','/app-ciudadana.html','/styles-pwa.css','/app-ciudadana.js','/manifest.json','/pwa-192.png','/pwa-512.png','/api/ciudadano/contactos',...[0,1,2,3].map(i=>'/ciudad'+i+'.svg')]
self.addEventListener('install',e=>e.waitUntil(caches.open(cache).then(c=>c.addAll(assets)).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const k of await caches.keys())if(k.startsWith('sem-ciudad-')&&k!==cache)await caches.delete(k);await self.clients.claim()})()))
self.addEventListener('fetch',e=>{
 const url=new URL(e.request.url)
 if(url.origin!==location.origin||e.request.method!=='GET'||!assets.includes(url.pathname))return
 e.respondWith(fetch(e.request).then(async r=>{if(r.ok)await (await caches.open(cache)).put(url.pathname,r.clone());return r}).catch(()=>caches.match(url.pathname)))
})
self.addEventListener('push',e=>e.waitUntil(self.registration.showNotification('Lima Activa · Nuevo aviso',{body:'Abre tu turno para consultar el reporte.',icon:'/pwa-192.png',vibrate:[300,100,300],requireInteraction:true})))
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(clients.matchAll({type:'window'}).then(list=>list.find(c=>c.url.includes('app-ciudadana.html'))?.focus()||clients.openWindow('/app-ciudadana.html#agent')))})
