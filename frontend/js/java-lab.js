import {$,api} from './api.js'

const modules=[
 ['generador','1. Dataset','GeneradorEventos.java','3 000 eventos ficticios con semilla fija'],
 ['recursividad','2. Recursividad','Recursividad.java','Traza de pila, hora pico, búsqueda binaria y backtracking'],
 ['arbol','3. Árbol CART','ArbolDecision.java','Gini, poda, matriz de confusión y código if/else'],
 ['weka','4. Weka J48','ConWeka.java','Validación cruzada de 10 pliegues']
]

export function mountJava(signal){
 const panel=document.createElement('article')
 panel.id='javaLab'
 panel.innerHTML=`
  <small>S3 · SIMULACIÓN AISLADA</small>
  <h2>Laboratorio IA y Recursividad (Java)</h2>
  <p>Compila y ejecuta los archivos del proyecto con datos ficticios. El historial y las alertas no cambian.</p>
  <div class="actions"><button class="primary" data-run="todos">Ejecutar todos los modelos Java</button>
  <button id="javaChart">Ver simulación en los gráficos de S3</button></div>
  <div id="javaState" role="status" aria-live="polite">Listo para ejecutar. También puedes elegir un programa.</div>
  <div class="risk-kpis" id="javaMetrics"></div>
  <div id="javaPeak"></div>
  `+modules.map(([key,label,file,desc])=>`<div class="java-row">
   <details id="java-${key}"><summary>${label} <span>Sin ejecutar</span></summary>
   <code>${file}</code><p>${desc}</p><section></section></details>
   <button data-run="${key}" aria-label="Ejecutar ${file}">Ejecutar ${label.slice(3)}</button></div>`).join('')
 $('#riskReport').after(panel)
 const state=$('#javaState'),cards=$('#javaMetrics'),results={}
 function status(text,kind){state.dataset.kind=kind;state.textContent=text}
 function metrics(){
  const m=Object.assign({},...Object.values(results).map(item=>item.metricas))
  const pct=n=>n==null?'—':n.toLocaleString('es-PE',{maximumFractionDigits:4})+' %'
  cards.replaceChildren()
  for(const [label,value,note] of [
   ['Eventos simulados',m.total_eventos?.toLocaleString('es-PE')??'—','eventos_cruce.csv'],
   ['Hora pico',m.hora_pico??'—',m.eventos_pico?m.eventos_pico+' eventos · divide y vencerás':'Divide y vencerás'],
   ['Exactitud CART',pct(m.exactitud_prueba),'Gini · conjunto de prueba'],
   ['Nodos del árbol',m.nodos_antes==null?'—':m.nodos_antes+' → '+m.nodos_despues,'Antes y después de la poda'],
   ['Exactitud Weka J48',pct(m.exactitud_weka),results.weka?.estado==='aviso'?'Faltan dependencias':'Validación de 10 pliegues']
  ]){
   const card=document.createElement('div')
   for(const [tag,text] of [['span',label],['strong',value],['small',note]]){
    const el=document.createElement(tag);el.textContent=text;card.append(el)
   }
   cards.append(card)
  }
  $('#javaPeak').textContent=m.hora_pico?'La hora pico suma SOSPECHOSO y ALERTA. En caso de empate, Java muestra la primera hora y el gráfico de S3 muestra todas.':''
 }
 function consoleView(key,r,individual){
  const box=$('#java-'+key),body=box.querySelector('section'),badge=box.querySelector('span')
  body.replaceChildren()
  badge.dataset.kind=r.estado
  badge.textContent=({ok:'Completado',aviso:'Aviso',error:'Error'})[r.estado]+' · '+r.tiempo_ms+' ms'
  box.open=individual||r.estado!=='ok'
  for(const [title,text] of [['Diagnóstico',r.mensaje],['Salida de consola',r.salida_consola],['Mensajes del compilador o de Java (stderr)',r.stderr]]){
   if(!text)continue
   const label=document.createElement('small'),pre=document.createElement('pre')
   label.textContent=title;pre.textContent=text;pre.tabIndex=0
   body.append(label,pre)
  }
 }
 metrics()
 $('#javaChart').onclick=()=>{
  const source=$('#riskSource')
  source.value='simulado';source.dispatchEvent(new Event('change'))
  $('.risk-controls').scrollIntoView({behavior:'smooth',block:'start'})
 }
 panel.querySelectorAll('[data-run]').forEach(button=>button.onclick=async()=>{
  const modulo=button.dataset.run
  const controls=panel.querySelectorAll('button')
  controls.forEach(b=>b.disabled=true)
  const start=Date.now()
  const tick=()=>status('Compilando y ejecutando Java · '+Math.floor((Date.now()-start)/1000)+' s','busy')
  tick()
  const timer=setInterval(tick,1000)
  try{
   const data=await api('s3/ejecutar-java','POST',{modulo},signal)
   if(signal.aborted)return
   if(data.modulos.generador){
    for(const [key] of modules){
     delete results[key]
     const box=$('#java-'+key)
     box.open=false;box.querySelector('section').replaceChildren()
     const badge=box.querySelector('span')
     badge.textContent='Sin ejecutar';delete badge.dataset.kind
    }
   }
   for(const [key,item] of Object.entries(data.modulos)){
    results[key]=item
    consoleView(key,item,modulo!=='todos')
   }
   metrics()
   const failed=data.estado==='error'
   status([data.mensaje||(failed?'Revisa los errores en la consola desplegada.':'Ejecución finalizada.'),data.tiempo_ms+' ms',...data.avisos].join(' · '),failed?'error':data.avisos.length?'aviso':'ok')
   if(data.modulos.generador?.estado==='ok'&&$('#riskSource').value==='simulado')$('#riskSource').dispatchEvent(new Event('change'))
  }catch(e){if(!signal.aborted)status(e.message,'error')}
  finally{clearInterval(timer);controls.forEach(b=>b.disabled=false)}
 })
}
