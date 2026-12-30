import {api,esc} from './api.js'
const labels={personas:'Personas',motos:'Motos',casco:'Casco',placa:'Placa',arma_fuego:'Arma de fuego',cuchillo:'Arma blanca',pose:'Pose',pelea:'Pelea',cruce:'Arma + muñeca'}
export function badges(camera){
 const lab=camera.laboratorio
 const lim=lab?.limites
 const profile=lim?.n_confirmar && Object.keys(lab.versiones).length
  ? '<span class="cap demo">Experimental · '+esc(Object.values(lab.versiones).join(' · '))+
    ' · '+esc([lab.versiones.casco && ('Casco ≥ '+lim.casco+' · Sin casco ≥ '+lim.sin_casco+' · N_CONFIRMAR '+lim.n_confirmar),
    lab.versiones.placas && ('Placa ≥ '+lim.placa)].filter(Boolean).join(' · '))+'</span>' : ''
 return profile+Object.entries(labels).map(([key,label])=>{
  const value=camera.capacidades?.[key]??'Desconocido'
  const tone=({'No disponible':'off','Desconocido':'unknown','Experimental':'demo'})[value]||'live'
  return '<span class="cap '+tone+'">'+label+'<b>'+esc(value)+'</b></span>'
 }).join('')
}
export function watchCapabilities(signal){
 const el=document.querySelector('#availability')
 async function refresh(){
  try{
   const cameras=await api('cameras','GET',undefined,signal)
   if(!signal.aborted)el.innerHTML=cameras.map(c=>'<section><strong>'+esc(c.name)+'</strong> · '+esc(c.status)+'<div class="caps">'+badges(c)+'</div></section>').join('')||'Sin cámaras asignadas'
  }catch{if(!signal.aborted)el.textContent='Desconocido · No se pudo consultar el estado'}
 }
 refresh()
 const timer=setInterval(refresh,2000)
 signal.addEventListener('abort',()=>clearInterval(timer))
}
