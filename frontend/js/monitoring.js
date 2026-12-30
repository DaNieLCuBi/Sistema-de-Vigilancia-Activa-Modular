import {$,api,esc,modal,notify} from './api.js'
import {badges} from "./capabilities.js"
async function stream(images,signal){
 const [first,...others]=images.keys()
 const id=first+'?extra='+others.join(',')
 const urls=new Map()
 signal.addEventListener('abort',()=>urls.forEach(url=>URL.revokeObjectURL(url)))
 while(!signal.aborted){
  try{
   let camera
   const reader=await api('video_feed/'+id,'GET',undefined,signal)
   let pending=new Uint8Array(),length=0
   for(;;){
    const {value,done}=await reader.read()
    if(done)break
    const next=new Uint8Array(pending.length+value.length)
    next.set(pending);next.set(value,pending.length);pending=next
    while(true){
     if(!length){
      const head=new TextDecoder().decode(pending.subarray(0,160))
      const end=head.indexOf('\r\n\r\n')
      if(end<0)break
      camera=Number(/X-Camera: (\d+)/i.exec(head)[1])
      length=Number(/Content-Length: (\d+)/i.exec(head)[1])
      pending=pending.slice(end+4)
     }
     if(pending.length<length)break
     const prev=urls.get(camera)
     const url=URL.createObjectURL(new Blob([pending.slice(0,length)],{type:'image/jpeg'}))
     urls.set(camera,url);images.get(camera).src=url;URL.revokeObjectURL(prev)
     pending=pending.slice(length);length=0
    }
   }
  }catch(e){if(signal.aborted)return}
  await new Promise(r=>setTimeout(r,2500))
 }
}
export default async function monitoring(u,signal){
 const v=$('#view')
 v.innerHTML='<div class="row"><h1>Monitoreo en vivo</h1><div class="actions"><select id="select" aria-label="Cámara"></select><button id="full">⛶ Pantalla completa</button></div></div><div class="grid"></div><p id="summary"></p>'
 let key='',feeds
 const select=$('#select'),grid=$('.grid')
 $('#full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()
 signal.addEventListener('abort',()=>feeds?.abort())
 async function load(){
  const sources=await api('cameras','GET',undefined,signal)
  const real=sources.filter(c=>!c.test && c.status!=='Pausada')
  const useReal=real.some(c=>!['Reconectando','Error de IA'].includes(c.status))
  const cams=useReal ? real : sources.filter(c=>c.status!=='Pausada')
  if(signal.aborted)return
  if(!cams.some(c=>c.id==select.value))select.value=''
  const next=JSON.stringify(cams.map(c=>[c.id,c.name,c.modo,c.control,c.status==='Pausada']))+select.value
  if(key!==next){
   key=next;feeds?.abort();feeds=new AbortController()
   const value=select.value
   select.innerHTML='<option value="">Mosaico</option>'+cams.map(c=>'<option value="'+c.id+'">'+esc(c.name)+'</option>').join('')
   select.value=value
   grid.innerHTML=cams.length?'':'<article><h2>Sin cámaras asignadas</h2><p>'+(u.role==='ADMIN'?'Registra una fuente desde Administración.':'Solicita acceso al administrador.')+'</p></article>'
   const images=new Map()
   for(const c of cams.filter(c=>!value||c.id==value)){
    const card=grid.appendChild(document.createElement('article'))
    card.className='camera'
    card.innerHTML='<div class="row"><b>'+esc(c.name)+'</b><small id="cam'+c.id+'"></small></div><div class="video"><img alt=""></div><div class="actions">'+(c.control?'<button class="adjust">Ajustar imagen</button>':'')+(u.role!=='OPERADOR'||u.manual?'<button class="danger">Reportar</button>':'')+'<button class="expand">⛶</button></div>'
    if(!c.test){
     const mode=document.createElement('select')
     mode.setAttribute('aria-label','Sistema de '+c.name)
     mode.innerHTML='<option value="MODO_SISTEMA_1">Sistema 1 · Tránsito</option><option value="MODO_SISTEMA_2">Sistema 2 · Pose</option>'
     mode.value=c.modo
     mode.disabled=u.role!=='ADMIN'
     mode.onchange=async()=>{
      try{await api('cameras/'+c.id+'/modo','PUT',{modo:mode.value});await load()}
      catch(error){mode.value=c.modo;throw error}
     }
     card.querySelector('.actions').prepend(mode)
    }
    const chips=card.appendChild(document.createElement('div'));chips.className='caps';chips.id='caps'+c.id
    const img=card.querySelector('img')
    if(c.status!=='Pausada')images.set(c.id,img)
    card.querySelector('.expand').onclick=()=>document.fullscreenElement?document.exitFullscreen():card.requestFullscreen()
    if(c.control)card.querySelector('.adjust').onclick=async()=>{
     const o=(await api('cameras')).find(x=>x.id===c.id).settings
     modal('Ajustar imagen',['zoom','x','y'].map((k,i)=>'<label>'+['Zoom','Encuadre horizontal','Encuadre vertical'][i]+'<input type="range" min="'+(i?0:1)+'" max="'+(i?1:5)+'" step=".05" name="'+k+'" value="'+o[k]+'"></label>').join('')+'<label>Modo nocturno<select name="night">'+['AUTO','ON','OFF'].map(n=>'<option '+(n===o.night?'selected':'')+'>'+n+'</option>').join('')+'</select></label><label><input type="checkbox" name="focus" '+(o.focus?'checked':'')+'> Enfoque automático</label>',f=>api('cameras/'+c.id,'PATCH',{...Object.fromEntries(f),focus:f.has('focus')}))
    }
    const report=card.querySelector('.danger')
    if(report)report.onclick=()=>{
     modal('Reporte manual · '+c.name,'<p>La declaración del operador es la fuente primaria.</p><label>Presencia de arma declarada por operador<select name="presencia"><option value="">Sin declaración</option><option value="SI">Sí</option><option value="NO">No</option></select></label><label>Gesto de arma declarado por operador<select name="gesto"><option value="">Sin declaración</option><option value="SI">Sí</option><option value="NO">No</option></select></label>',async f=>{
      await api('manual/'+c.id,'POST',{presencia_arma_operador:f.get('presencia')||null,gesto_arma_operador:f.get('gesto')||null})
      notify('Reporte en cola')
     })
    }
   }
   if(images.size)stream(images,feeds.signal)
  }
  for(const c of cams){const chips=$('#caps'+c.id);if(chips)chips.innerHTML=badges(c);const s=$('#cam'+c.id);if(s)s.textContent='● '+(c.experimental?'DEMO / Revisi\u00f3n humana / ':'')+c.status+' · '+c.fps+' FPS'+(c.test?'':' · IA '+(c.ia==='Activa'?c.ai_fps+' FPS':c.ia))}
  $('#summary').textContent=cams.length+' fuentes autorizadas'+(cams.some(c=>c.test)?' · Las señales de prueba son sintéticas y no ejecutan IA.':'')
 }
 select.onchange=load
 const timer=setInterval(load,4000)
 signal.addEventListener('abort',()=>clearInterval(timer))
 await load()
}

