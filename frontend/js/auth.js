import {$,api,exit,notify} from './api.js'
if($('#login')){
 $('#login').onsubmit=async e=>{
  e.preventDefault()
  const data=Object.fromEntries(new FormData(e.target))
  sessionStorage.jwt=(await api('auth/login','POST',data)).token
  location.replace('/dashboard.html')
 }
}else{
 const u=await api('auth/me')
 $('#user').textContent=u.name+' · '+u.role
 $('#logout').onclick=async()=>{try{await api('auth/logout','POST')}finally{exit()}}
 const tick=()=>$('time').textContent=new Date().toLocaleString('es-PE',{timeZone:'America/Lima',hour12:false})
 tick();setInterval(tick,1000)
 let controller
 if(u.role!=='OPERADOR'){
  const engine=$('#engine')
  async function refresh(){
   const state=await api('estado')
   const gpu=state.dispositivo==='cuda:0'
   engine.hidden=false
   engine.disabled=u.role!=='ADMIN'||!state.gpu_disponible
   engine.textContent=(state.cambiando?'Cargando · ':'Motor · ')+(gpu?'⚡ GPU · CUDA':'🖥️ CPU')
   engine.title=state.hardware[state.dispositivo]+(state.activo?'':' · en espera')
   engine.onclick=async()=>{
    engine.disabled=true
    try{await api('dispositivo','POST',{dispositivo:gpu?'cpu':'cuda:0'})}
    finally{await refresh()}
   }
  }
  refresh();setInterval(refresh,5000)
 }
 const pages=[['monitoring','S1 · Monitoreo']]
 if(u.role!=='OPERADOR')pages.push(['behavior','S2 · Alertas'])
 else setInterval(async()=>{sessionStorage.jwt=(await api('auth/renew','POST')).token},1200000)
 if(u.role==='ADMIN')pages.push(['analytics','S3 · Analítica'],['admin','Administración'])
 async function open(page,b){
  controller?.abort();controller=new AbortController()
  document.querySelectorAll('nav button').forEach(x=>x.classList.toggle('active',x===b))
  $('#view').replaceChildren()
  const signal=controller.signal
  const module=await import('./'+page+'.js')
  if(!signal.aborted)await module.default(u,signal)
 }
 for(const [page,label] of pages){
  const b=$('nav').appendChild(document.createElement('button'))
  b.textContent=label;b.onclick=()=>open(page,b)
 }
 document.body.hidden=false
 $('nav button').click()
}
