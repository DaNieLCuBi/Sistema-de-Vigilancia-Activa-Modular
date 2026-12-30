import {watchCapabilities} from './capabilities.js'
import {mountSpec} from './spec.js'
import {mountForensics} from './forensics.js'
import {mountDataset} from './dataset.js'
import {mountJava} from './java-lab.js'
import {$,api,esc} from './api.js'
import {mountRisk} from './risk.js'
export default async function analytics(u,signal){
 $('#view').innerHTML='<h1>Analítica</h1><details open><summary>Disponibilidad por cámara · Los modelos experimentales se excluyen del historial</summary><div id="availability"></div></details><section id="experimentStats"></section><section id="liveStats"></section><div class="row risk-controls"><h2>Riesgo por evento</h2><div class="actions"><button id="openLab">Laboratorio Java</button><select id="riskSource" aria-label="Origen de los eventos"><option value="historial">Historial global · Todas las fechas</option><option value="real">Historial real · Por fecha</option><option value="simulado">Simulación Java · Mis datos de prueba</option></select><input type="date" id="riskDate" aria-label="Fecha de Lima"></div></div><section id="riskReport"></section>'
 if(u.role==='ADMIN'){mountForensics(signal);mountSpec(signal)}
 watchCapabilities(signal)
 mountRisk(signal)
 mountJava(signal)
 mountDataset(signal)
 $('#openLab').onclick=()=>$('#javaLab').scrollIntoView({behavior:'smooth'})
 function chart(title,cams,key){
  const counts={}
  for(const c of cams)for(const [k,v] of Object.entries(c[key]))counts[k]=(counts[k]||0)+v
  const max=Math.max(1,...Object.values(counts))
  return '<article><h2>'+title+'</h2>'+(Object.entries(counts).map(([k,n])=>'<div class="row item">'+esc(k.replaceAll('_',' '))+'<b>'+n.toLocaleString('es-PE')+'</b></div><div class="track"><div style="width:'+100*n/max+'%"></div></div>').join('')||'<p>Sin datos de inferencia.</p>')+'</article>'
 }
 async function load(){
  const {cameras,errors,experimental=[]}=await api('analytics','GET',undefined,signal)
  if(signal.aborted)return
  $('#experimentStats').innerHTML=experimental.length?
   '<h2>Experimental · Tránsito</h2><p>'+experimental.map(c=>esc(c.name)+' · '+esc(Object.values(c.versiones).join(' · ')||'Sin especialista activo')).join('<br>')+
   '</p><div class="grid">'+chart('Detecciones actuales',experimental,'scene')+chart('Observaciones de sesión',experimental,'total')+
   '</div><p>Se cuenta una observación por cámara, clase e ID hasta que deje de verse durante 10 s. Se excluye del historial operativo y del entrenamiento.</p>':''
  $('#liveStats').innerHTML='<h2>Monitoreo en tiempo real</h2><p>'+cameras.length+' fuentes activas · '+errors+' incidencias de cola o auditoría</p><div class="grid">'+chart('Escena actual',cameras,'scene')+chart('Detecciones de la sesión',cameras,'total')+'</div><p>El acumulado suma detecciones por fotograma desde el inicio de cada captura. Una persona puede aparecer en varios fotogramas.</p>'
 }
 const timer=setInterval(load,2500);signal.addEventListener('abort',()=>clearInterval(timer));await load()
}
