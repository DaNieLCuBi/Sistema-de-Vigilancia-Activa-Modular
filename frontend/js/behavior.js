import {alertCard} from '../alert-card.js'
import {$,api,esc,modal} from './api.js'
import {watchCapabilities} from "./capabilities.js"
export default async function behavior(u,signal){
 $('#view').innerHTML='<div class="row"><h1>Comportamientos y alertas</h1><div class="actions"><button id="alarm">Activar sonido</button><input aria-label="Volumen" id="volume" type="range" min="0" max="1" step=".05" value=".4"></div></div><details open class="availability"><summary>Capacidades por cámara · Ahora</summary><div id="availability"></div></details><details open class="availability"><summary>Experimental · Historial de sesión</summary><p>Revisión humana · Hasta 100 registros en hora de Lima. Se excluyen del dataset y del despacho.</p><div id="labEvents"></div></details><div id="events"></div><div class="actions"><button id="latest">Recientes</button><button id="more">Anteriores</button></div>'
 watchCapabilities(signal)
 const panel=$('#labEvents')
 const lima=new Intl.DateTimeFormat('es-PE',{dateStyle:'short',timeStyle:'medium',timeZone:'America/Lima'})
 async function refreshLab(){
  try{
   const rows=await api('experimental/alerts','GET',undefined,signal)
   if(signal.aborted)return
   const html=rows.map(r=>'<div class="item"><b>'+esc(r.etiqueta)+'</b> · '+esc(r.camara)+' · '+esc(r.id)+
    ' · '+(100*r.confianza).toFixed(1)+' %<br><small>'+esc(lima.format(new Date(r.fecha)))+' · Experimental · '+esc(r.modelo)+
    ' · Umbral '+esc(r.etiqueta==='PLACA DETECTADA'?r.perfil.placa:r.etiqueta==='CON CASCO'?r.perfil.casco:r.perfil.sin_casco)+
    (r.etiqueta==='SIN CASCO'?' · N_CONFIRMAR '+esc(r.perfil.n_confirmar):'')+'</small></div>').join('')
   const content=html||'Sin observaciones experimentales en esta sesión.'
   if(panel.innerHTML!==content)panel.innerHTML=content
  }catch{if(!signal.aborted)panel.textContent='Historial experimental no disponible.'}
  if(!signal.aborted)setTimeout(()=>{if(!signal.aborted)refreshLab()},1500)
 }
 refreshLab()
 let ctx,enabled=false,last,before=0,end=0
 $('#alarm').onclick=async()=>{
  ctx??=new AudioContext();await ctx.resume();enabled=!enabled
  $('#alarm').textContent=enabled?'Silenciar':'Activar sonido'
 }
 async function update(){
  const rows=await api('alerts?before='+before,'GET',undefined,signal)
  if(signal.aborted)return
  const top=rows[0]?.id||0
  if(!before&&enabled&&last!==undefined&&top>last){
   const tone=ctx.createOscillator(),gain=ctx.createGain()
   gain.gain.value=Number($('#volume').value);tone.frequency.value=760
   tone.connect(gain).connect(ctx.destination);tone.start();tone.stop(ctx.currentTime+.4)
  }
  const version=JSON.stringify(rows)
  if(version===update.version)return
  update.version=version
  if(!before)last=top
  end=rows.at(-1)?.id
  $('#more').disabled=rows.length<50
  $('#latest').disabled=!before
  const opened=new Set([...document.querySelectorAll('#events details[open]')].map(el=>el.dataset.open))
  $('#events').innerHTML=rows.map(r=>{
   const v=alertCard(r)
   const status=r.estado==='PENDIENTE'?'Sin asignar':r.estado
   const manual=r.observaciones?.manual
   const operator='<p><b>Declaración del operador</b><br>Presencia: '+esc(r.observaciones?.presencia_arma_operador??'Sin declaración')+' · Gesto: '+esc(r.observaciones?.gesto_arma_operador??'Sin declaración')+'</p>'
   const experimental=manual?'<div class="armsManual"><button data-evaluate-arms="'+r.id+'">Evaluar captura con armas.pt (experimental)</button><div data-arms-result="'+r.id+'"><small>armas.pt permanece en cuarentena y no modifica la declaración humana ni el CSV.</small></div></div>':''
   return `<article class="caseBrief"><details data-open="${r.id}"><summary><small>${v.priority}</small> · #${r.id} · ${v.headline}<br><span>${esc(r.camera)} · ${v.time} · ${esc(status)}</span></summary>
    ${v.place}${v.content}<button data-id="${r.id}">Ver evidencia verificada</button>
    ${operator}${experimental}
    ${r.hash_cierre?'<button data-id="'+r.id+'" data-close="1">Ver cierre</button>':''}
    ${v.details.replace('<details ','<details data-open="tech-'+r.id+'" ').replace('</details>','<p>SHA-256 · '+esc(r.digest)+'</p>'+(r.hash_cierre?'<p>Cierre · '+esc(r.hash_cierre)+'</p>':'')+'</details>')}</details></article>`
  }).join('')||'<article>Sin alertas registradas en esta página.</article>'
  document.querySelectorAll('#events details').forEach(el=>{el.open=opened.has(el.dataset.open)})
  if(u.role==='ADMIN')document.querySelectorAll('#events article > details').forEach((detail,index)=>{
   const r=rows[index],btn=document.createElement('button')
   btn.textContent=r.nivel_riesgo?'Revisión · '+r.nivel_riesgo+' · '+r.tipo_objeto:'Corregir clasificación'
   detail.append(' ',btn)
   btn.onclick=()=>{
    const options=(values,current)=>values.map(v=>'<option '+(current===v?'selected':'')+'>'+v+'</option>').join('')
    modal('Revisar evento #'+r.id,'<p>Clasifica el evento según la evidencia disponible. Tu revisión se refleja en S3 y en la app. Vacía ambos campos para restaurar la sugerencia automática.</p><label>Tipo de objeto<select name="kind"><option value="">Sin clasificar</option>'+options(['MOTO','PEATON','AUTO','GRUPO_PERSONAS','OTRO'],r.tipo_objeto||r.auto_tipo)+'</select></label><label>Nivel<select name="level"><option value="">Pendiente</option>'+options(['NORMAL','SOSPECHOSO','ALERTA'],r.nivel_riesgo||r.auto_nivel)+'</select></label>',async f=>{
      await api('analytics/revision/'+r.id,'PUT',{kind:f.get('kind')||null,level:f.get('level')||null})
      await update()
    })
   }
  })
  document.querySelectorAll('[data-id]').forEach(b=>b.onclick=async()=>{
   const file=await api('despacho/'+b.dataset.id+'/foto?cierre='+(b.dataset.close||0))
   const url=URL.createObjectURL(file)
   if(file.type==='video/mp4')modal('Evidencia','<video style="width:100%" controls src="'+url+'"></video>')
   else
   modal('Evidencia','<img src="'+url+'" alt="Evidencia">')
   $('dialog').onclose=()=>URL.revokeObjectURL(url)
  })
  document.querySelectorAll('[data-evaluate-arms]').forEach(b=>b.onclick=async()=>{
   const output=document.querySelector('[data-arms-result="'+b.dataset.evaluateArms+'"]')
   output.textContent='Ejecutando pre-evaluación experimental…'
   try{
    const r=await api('alerts/'+b.dataset.evaluateArms+'/evaluar-armas-experimental','POST',{})
    output.innerHTML='<p><b>'+esc(r.estado)+'</b></p><p>Umbral usado: '+esc(r.umbral)+'. '+esc(r.advertencia)+'</p>'+
      (r.detecciones.length?r.detecciones.map(d=>'<p>'+esc(d.clase)+' · confianza '+esc(d.confianza)+' · caja '+esc(d.caja.join(', '))+'</p>').join(''):'<p>Sin detecciones al umbral 0,65.</p>')+
      '<small>La declaración del operador conserva prioridad. Resultado subordinado y no confirmado.</small>'
   }catch(e){output.textContent=e.message}
  })
 }
 $('#more').onclick=()=>{before=end;update()}
 $('#latest').onclick=()=>{last=undefined;before=0;update()}
 const timer=setInterval(()=>{if(!before)update()},3000)
 signal.addEventListener('abort',()=>{clearInterval(timer);ctx?.close()})
 await update()
}
