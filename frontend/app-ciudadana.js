import {alertCard} from './alert-card.js'
const $=s=>document.querySelector(s),main=$('main')
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const icon=d=>'<svg viewBox="0 0 24 24"><path d="'+d+'"/></svg>'
const user=icon('M8 7a4 4 0 1 0 8 0a4 4 0 1 0 -8 0M4 21v-2a8 6 0 0 1 16 0v2Z')
$('#profile').innerHTML=user
$('#bell').innerHTML=icon('M4 17h16l-2-4V9a6 6 0 0 0-12 0v4ZM10 20q2 3 4 0')
$('#profile').onclick=()=>go('agent')
$('#bell').onclick=()=>go(sessionStorage.turn?'agent':'news')
const categories=['Seguridad / Robo / Sospechoso','Limpieza / Basura / Desmonte','Orden Urbano / Obstrucción Vial','Alumbrado / Infraestructura Dañada','Emergencia / Accidente']
let observer,timer,flash,stream,sound,previous,screen=0,urls=[]
function say(t){const out=$('output');out.hidden=false;out.textContent=t;clearTimeout(flash);flash=setTimeout(()=>out.hidden=true,5500)}
window.onunhandledrejection=e=>say(e.reason.message)
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>say('La instalación requiere HTTPS o localhost.'))
fetch('https://api.open-meteo.com/v1/forecast?latitude=-12.0464&longitude=-77.0428&current=temperature_2m').then(r=>r.json()).then(d=>$('#weather').textContent=Math.round(d.current.temperature_2m)+' °C · Open-Meteo').catch(()=>$('#weather').textContent='Clima no disponible')
async function api(path,body,headers={},snapshot=null){
 const auth=path.startsWith('despacho')||path==='auth/logout'
 if(auth)headers.Authorization='Bearer '+sessionStorage.turn
 if(body&&!(body instanceof Blob)){headers['Content-Type']='application/json';body=JSON.stringify(body)}
 if(snapshot?.etag)headers['If-None-Match']=snapshot.etag
 const r=await fetch('/api/'+path,{headers,method:body?'POST':'GET',body,signal:snapshot?AbortSignal.timeout?.(10000):undefined})
 if(snapshot&&r.status===304)return snapshot.rows
 if(snapshot&&r.ok){
  const rows=await r.json()
  snapshot.rows=rows;snapshot.etag=r.headers.get('etag')
  return rows
 }
 if(!r.ok){
  if(auth&&r.status===401){delete sessionStorage.turn;go('agent')}
  const error=await r.json().catch(()=>({}))
  throw Error(typeof error.detail==='string'?error.detail:'No se completó la solicitud')
 }
 if(r.status===204)return null
 return path.endsWith('/foto')?r.blob():r.json()
}
function go(page){if(location.hash==='#'+page)render();else location.hash=page}
document.onclick=e=>{const b=e.target.closest('[data-go]');if(b)go(b.dataset.go)}
window.onhashchange=render
function stop(){stream?.getTracks().forEach(t=>t.stop());stream=null}
function photo(n){
 const i=['Seguridad','Obras y Limpieza','Alertas Viales','Prevención'].indexOf(n.categoria)
 const fallback='<div class="photo shot'+Math.max(i,0)+'" role="img" aria-label="Imagen referencial de '+esc(n.categoria)+'"></div>'
 return '<div class="coverPhoto">'+fallback+(n.imagen_url.startsWith('https://')?'<img alt="" referrerpolicy="no-referrer" src="'+esc(n.imagen_url)+'">':'')+'<small>Imagen referencial</small></div>'
}
document.addEventListener('error',e=>{if(e.target.matches?.('.coverPhoto img'))e.target.remove()},true)
function cards(rows){return rows.map(n=>'<article>'+photo(n)+'<small>'+esc(n.categoria)+' · '+new Date(n.fecha_creacion).toLocaleDateString('es-PE')+'</small><h3>'+esc(n.titulo)+'</h3><p>'+esc(n.resumen)+'</p><details><summary>Leer comunicado</summary><p>'+esc(n.contenido)+'</p></details></article>').join('')||'<p>Sin publicaciones.</p>'}
async function render(){
 const id=++screen
 observer?.disconnect();stop();clearInterval(timer);urls.forEach(x=>URL.revokeObjectURL(x));urls=[]
 const page=location.hash.slice(1)||'home'
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('on',b.dataset.go===page))
 window.scrollTo(0,0)
 if(page==='report')return report()
 if(page==='agent')return agent(id)
 if(page==='contacts'){
  main.innerHTML='<h1>Contactos de emergencia</h1><input type="search" aria-label="Buscar contacto" placeholder="Distrito, servicio o número"><section></section><a class="link" href="https://www.gob.pe/547-telefonos-de-emergencia">Directorio del Estado ↗</a>'
  const list=await api('ciudadano/contactos')
  if(screen!==id)return
  const clean=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
  $('input').oninput=()=>{
   let group=''
   $('section').innerHTML=list.filter(c=>clean(c.grupo+c.nombre+c.telefono).includes(clean($('input').value))).map(c=>{
    let h=group!==c.grupo?'<h2>'+esc(c.grupo)+'</h2>':''
    group=c.grupo
    const wa=c.nombre.includes('WhatsApp')
    return h+'<article class="row"><strong>'+esc(c.nombre)+'</strong><a class="call" href="'+(wa?'https://wa.me/51':'tel:')+esc(c.telefono)+'">'+(wa?'Escribir':'☎ '+esc(c.telefono))+'</a></article>'
   }).join('')||'<p>Sin resultados</p>'
  };$('input').oninput();return
 }
 if(page==='news'||page==='sector'){
  main.innerHTML=page==='news'?'<h1>Noticias y comunicados</h1><section></section>':'<div class="photo shot2"></div><h1>Estado del sector · Lima</h1><p>Solo avisos públicos de seguridad y tránsito. Este piloto no certifica la seguridad de una zona.</p><section></section>'
 }else{
  const entries=[['report','Reporte ciudadano','M4 6h5l2-3h4l2 3h4v14H3V6ZM8 13a4 4 0 1 0 8 0a4 4 0 1 0 -8 0'],['news','Noticias','M4 4h16v16H4ZM8 9h8M8 13h8M8 17h5'],['contacts','Contacto de emergencia','M3 4l5-1 2 6-3 2q2 4 6 6l2-3 6 2-1 5Q5 20 3 4Z'],['agent','Acceso agente','M12 2l9 4v6q0 6-9 10-9-4-9-10V6ZM8 12l3 3 5-6']]
  main.innerHTML='<button class="hero" data-go="sector"><span>LIMA ACTIVA</span><strong>Lima segura<br>y ordenada</strong>Ver estado del sector →</button><h2>¿Qué necesitas?</h2><div class="links">'+entries.map(([k,l,d])=>'<button data-go="'+k+'"><i>'+icon(d)+'</i>'+l+'</button>').join('')+'</div><h2>En tu ciudad</h2><section></section><small>Piloto SEM-LIMA-001 · No sustituye a las centrales de emergencia.</small>'
 }
 async function refresh(){
  const rows=await api('noticias')
  if(screen!==id)return
  const html=cards(page==='home'?rows.slice(0,2):page==='sector'?rows.filter(n=>['Seguridad','Alertas Viales'].includes(n.categoria)&&!n.titulo.startsWith('[Ejemplo]')):rows)
  if($('section').dataset.version!==html){$('section').innerHTML=html;$('section').dataset.version=html}
 }
 timer=setInterval(refresh,30000);await refresh()
}
async function media(file,photo=false){
 if(!file||!file.size)throw Error('Selecciona un archivo')
 if(file.size>12582912)throw Error('El archivo supera 12 MB')
 if(file.type==='video/mp4'&&!photo||file.type==='image/jpeg')return file
 if(!file.type.startsWith('image/'))throw Error('Usa una foto o MP4')
 const bitmap=await createImageBitmap(file)
 const canvas=document.createElement('canvas');canvas.width=bitmap.width;canvas.height=bitmap.height
 canvas.getContext('2d').drawImage(bitmap,0,0);bitmap.close()
 return new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',.93))
}
function report(){
 main.innerHTML='<div class="photo shot3"></div><h1>Reporte ciudadano</h1><p>Describe lo que ves, adjunta una imagen y verifica tu ubicación antes de enviar.</p><a href="tel:105">Peligro inmediato · 105</a><form><label>Categoría<select name="categoria">'+categories.map(c=>'<option>'+c+'</option>').join('')+'</select></label><label>¿Qué ocurrió?<textarea required minlength="4" maxlength="700" name="descripcion"></textarea></label><label>Foto o MP4 · hasta 12 MB<input type="file" accept="image/*,video/mp4" capture="environment" required></label><button type="button" id="gallery">Usar galería</button><div id="preview"></div><button type="button" id="gps">Actualizar ubicación</button><p id="position">Buscando GPS…</p><label><input type="checkbox" required> Autorizo compartir ubicación y evidencia con la central y agentes, y su análisis con Gemini si está habilitado.</label><small>Las imágenes distintas de JPEG se convierten antes del envío. El hash corresponde al archivo recibido.</small><button class="green">Enviar reporte</button></form>'
 let coords
 const position=$('#position'),file=$('[type=file]')
 let previewURL
 file.onchange=()=>{
  const f=file.files[0],box=$('#preview')
  box.replaceChildren()
  if(previewURL)URL.revokeObjectURL(previewURL)
  if(!f)return
  const el=document.createElement(f.type.startsWith('video/')?'video':'img')
  el.controls=true;el.alt='Vista previa del reporte'
  previewURL=URL.createObjectURL(f);urls.push(previewURL);el.src=previewURL;box.append(el)
 }
 $('#gallery').onclick=()=>{file.removeAttribute('capture');file.click()}
 $('#gps').onclick=()=>{
  coords=null;position.textContent='Localizando…'
  if(!navigator.geolocation){position.textContent='El GPS requiere HTTPS.';return}
  navigator.geolocation.getCurrentPosition(({coords:c})=>{
   coords={lat:c.latitude,lon:c.longitude};position.textContent=c.latitude.toFixed(5)+', '+c.longitude.toFixed(5)+' · ±'+Math.ceil(c.accuracy)+' m'
   const link=document.createElement('a')
   link.href='https://www.google.com/maps/search/?api=1&query='+c.latitude+','+c.longitude
   link.textContent='Verificar en el mapa';link.target='_blank';link.rel='noopener';position.append(' ',link)
  },()=>position.textContent='Activa el permiso de ubicación y vuelve a intentar.',{enableHighAccuracy:true,timeout:12000})
 };$('#gps').click()
 $('form').onsubmit=async e=>{
  e.preventDefault()
  if(!coords)return say('Falta la ubicación')
  const f=e.target,b=e.submitter;b.disabled=true
  try{
   const data={...coords,categoria:f.elements.categoria.value,descripcion:f.elements.descripcion.value}
   const r=await api('ciudadano/reportar',await media(file.files[0]),{'X-Reporte':btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(data))))})
   if(f.isConnected)main.innerHTML='<article><h1>Reporte recibido · #'+r.id+'</h1><p>Guarda este comprobante. La recepción no confirma el envío de una unidad.</p>SHA-256<br><code>'+esc(r.sha256)+'</code></article><button data-go="home">Inicio</button>'
  }finally{b.disabled=false}
 }
}
async function agent(id){
 if(!sessionStorage.turn){
  main.innerHTML='<div class="photo shot0"></div><h1>Ingreso de agente</h1><form><label>Usuario<input name="name" autocomplete="username" required></label><label>Contraseña<input type="password" name="password" autocomplete="current-password" required></label><button class="green">Ver alertas</button><small>Usa la cuenta AGENTE creada en Administración.</small></form>'
  $('form').onsubmit=async e=>{
   e.preventDefault()
   const credentials=Object.fromEntries(new FormData(e.target))
   sessionStorage.turn=(await api('auth/agente',credentials)).token
   previous=null
   render()
  };return
 }
 main.innerHTML='<div class="row"><h1>Alertas de campo</h1><button id="leave">Salir</button></div><button id="push" class="green wide">Activar avisos y sonido</button><label>Ver<select id="scope"><option value="">Casos abiertos</option><option value="?history=true">Historial · últimos 100</option></select></label><p id="status"></p><section></section>'
 $('#leave').onclick=async()=>{try{await api('auth/logout',{})}finally{delete sessionStorage.turn;render()}}
 $('#push').onclick=async()=>{
  sound??=new AudioContext();await sound.resume()
  if(!window.PushManager||!window.Notification||await Notification.requestPermission()!=='granted')return say('Solo sonido en primer plano')
  const reg=await navigator.serviceWorker.ready
  const {key}=await api('despacho/push')
  const old=await reg.pushManager.getSubscription()
  if(old)await old.unsubscribe()
  const sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key})
  await api('despacho/push',{endpoint:sub.endpoint});say('Avisos activados para esta sesión')
 }
 let signature='',seq=0,busy=false,snapshot={}
 async function showEvidence(box){
  if(!box.isConnected||screen!==id||box.dataset.loading)return
  box.dataset.loading='1'
  try{
   const blob=await api(box.dataset.path+'/foto')
   if(!box.isConnected||screen!==id)return
   const url=URL.createObjectURL(blob);urls.push(url)
   const el=document.createElement(blob.type==='video/mp4'?'video':'img')
   el.alt='Evidencia del incidente · tocar para ampliar';el.controls=true;el.src=url
   if(el.tagName==='IMG'){
    const zoom=document.createElement('button')
    zoom.type='button';zoom.className='zoom';zoom.append(el)
    zoom.onclick=()=>{
     const d=document.createElement('dialog')
     d.innerHTML='<button>Cerrar imagen</button>'
     d.prepend(el.cloneNode());main.append(d);d.onclick=()=>d.close();d.onclose=()=>d.remove();d.showModal()
    }
    box.replaceChildren(zoom)
   }else box.replaceChildren(el)
  }catch{
   delete box.dataset.loading
   box.innerHTML='<button>Imagen no disponible · Reintentar</button>'
   box.firstChild.onclick=()=>showEvidence(box)
  }
 }
 observer=new IntersectionObserver(entries=>{
  for(const entry of entries)if(entry.isIntersecting){observer.unobserve(entry.target);showEvidence(entry.target)}
 },{rootMargin:'180px'})
 async function update(auto=false){
  if(screen!==id||auto&&(busy||document.hidden))return
  const turn=++seq,scope=$('#scope').value
  busy=true
  let rows
  try{rows=await api('despacho'+scope,null,{},snapshot)}
  catch{if(screen===id)$('#status').textContent='Sin conexión · Reintentando…';return}
  finally{if(turn===seq)busy=false}
  if(screen!==id||turn!==seq||scope!==$('#scope').value)return
  const top=rows[0]?.id||0
  if(previous!=null&&top>previous&&sound){
   const tone=sound.createOscillator(),gain=sound.createGain();gain.gain.value=.15;tone.connect(gain).connect(sound.destination);tone.start();tone.stop(sound.currentTime+.6)
  }
  previous=top
  $('#status').textContent=rows.length+(scope?' registros · ':' casos abiertos · ')+new Date().toLocaleTimeString()
  if(signature===JSON.stringify(rows))return
  signature=JSON.stringify(rows)
  const list=$('section')
  for(const node of [...list.children])if(!rows.some(r=>r.id==node.dataset.id&&r.estado===node.dataset.state)){
   const box=node.querySelector('.proof')
   observer.unobserve(box)
   const url=box.querySelector('img,video')?.src
   if(url){URL.revokeObjectURL(url);urls=urls.filter(x=>x!==url)}
   node.remove()
  }
  for(const [index,r] of rows.entries()){
   let a=list.querySelector('[data-id="'+r.id+'"]')
   const v=alertCard(r,true)
   const intro='<div class="row"><b>#'+r.id+' · '+esc(r.estado==='PENDIENTE'?'Sin asignar':r.estado)+'</b><small>'+v.priority+'</small></div><h3>'+v.headline+'</h3><small>'+esc(r.camera)+' · '+v.time+'</small>'+v.place
   const body=v.content+v.details
   if(a){
    if(a._intro!==intro){a.querySelector('.caseIntro').innerHTML=intro;a._intro=intro}
    if(a._body!==body){
     const open=a.querySelector('.caseData').open
     a.querySelector('.caseBody').innerHTML=body
     a.querySelector('.caseData').open=open
     a._body=body
    }
    continue
   }
   a=document.createElement('article');a.dataset.id=r.id;a.dataset.state=r.estado;a._intro=intro;a._body=body
   a.className='fieldCase'
   a.innerHTML='<div class="caseIntro">'+intro+'</div><div class="proof"></div><div class="caseBody">'+body+'</div><details><summary>Integridad de evidencia</summary><code>SHA-256 · '+esc(r.digest)+'</code></details>'+(r.estado==='PENDIENTE'?'<button class="green wide">Tomar caso</button>':r.estado==='CERRADO'?'<small>Intervención finalizada</small>':!r.propio?'<small>Asignado a otro agente</small>':'<form><label>Foto de intervención<input type="file" accept="image/*" capture="environment" required></label><button>Cerrar incidente</button></form>')
   const path='despacho/'+r.id,box=a.querySelector('.proof')
   box.dataset.path=path
   if(r.medio==='foto'){box.textContent='Cargando evidencia…';observer.observe(box)}
   else if(r.medio==='video'){box.innerHTML='<button>Ver video del reporte</button>';box.firstChild.onclick=()=>showEvidence(box)}
   else box.textContent='Este reporte no tiene evidencia adjunta'
   if(a.querySelector('form'))a.querySelector('form').onsubmit=async e=>{
    e.preventDefault();const result=await api(path+'/cerrar',await media(e.target.querySelector('input').files[0],true));say('Cierre registrado · '+result.sha256.slice(0,12));update()
   }
   else if(r.estado==='PENDIENTE')a.lastElementChild.onclick=async()=>{await api(path+'/tomar',{});update()}
   list.insertBefore(a,list.children[index]||null)
  }
 }
 $('#scope').onchange=()=>{snapshot={};signature='';previous=null;update()}
 timer=setInterval(()=>update(true),1000);await update()
}
render()
