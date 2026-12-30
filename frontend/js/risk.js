import {renderHistory} from './history-java.js'
import {$,api,esc} from './api.js'
const pad=n=>String(n).padStart(2,'0')
const num=n=>n.toLocaleString('es-PE')
function table(head,rows){
 return '<div class="risk-table"><table><thead><tr>'+head.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
}
function comparison(c){
 const models=Object.entries(c.models)
 const scores=models.map(([name,m])=>[name,m.accuracy+' %',m.recall+' %',m.matrix[2][0]+m.matrix[2][1]])
 const matrix=models[0][1].matrix
 const equal=models.every(([,m])=>JSON.stringify(m.matrix)===JSON.stringify(matrix))
 return '<article><small>COMPARACIÓN GUARDADA · RESUMEN.JSON · DATOS FICTICIOS</small><h2>¿Cuántas alertas detectó cada árbol?</h2><p>Profundidad máxima 5 · '+num(c.train)+' eventos de entrenamiento y '+num(c.test)+' de prueba. Ambos modelos recibieron los mismos casos.</p>'+
 table(['Modelo','Exactitud','Sensibilidad de ALERTA','Alertas omitidas'],scores)+
 '<p>Weka J48 · '+(c.weka==null?'Sin medición guardada. Consulta la ejecución en vivo del laboratorio.':c.weka+' % de exactitud en validación cruzada de 10 pliegues. La partición es distinta.')+'</p>'+
 '<details><summary>Ver matrices de confusión y profundidad</summary><p>Filas por etiqueta original y columnas por predicción.</p>'+
 (equal?models.slice(0,1):models).map(([name,m])=>'<h3>'+esc(equal?'Misma matriz para ambos árboles':name)+'</h3>'+table(['Etiqueta','NORMAL','SOSPECHOSO','ALERTA'],m.matrix.map((r,i)=>[['NORMAL','SOSPECHOSO','ALERTA'][i],...r]))).join('')+
 '<h3>Profundidad del árbol Java antes de la poda</h3>'+table(['Profundidad','Entrenamiento %','Prueba %','Nodos'],c.depths)+'</details>'+
 '<p>Búsqueda binaria · '+c.interval+' eventos el 14/11/2026 entre las 18:00 y las 21:00, sin incluir las 21:00.</p><small>La exactitud se refiere a etiquetas simuladas. El laboratorio no activa despachos ni modifica el historial real.</small></article>'
}
function paint(data,mode){
 const {counts,hourly,pending,objects,peaks,total,comparison:models}=data
 const flagged=counts[1]+counts[2],waiting=total-counts[0]-flagged
 const max=Math.max(1,...hourly.map(r=>r[1]+r[2]))
 const hourLabels=peaks.map(h=>pad(h)+':00').join(' y ')
 const bars=hourly.map(([,s,a],h)=>{
  const label=pad(h)+':00 · '+s+' sospechosos · '+a+' alertas'
  return '<div tabindex="0" class="risk-bar" title="'+label+'" aria-label="'+label+'"><div class="stack"><strong>'+(s+a)+'</strong><div style="height:'+100*a/max+'%;background:#ef795b"></div><div style="height:'+100*s/max+'%;background:#f6bb53"></div></div><span>'+pad(h)+'</span></div>'
 }).join('')
 return '<article class="risk-panel"><div class="row"><small>'+(models?'SIMULACIÓN JAVA · TODAS LAS FECHAS':'HISTORIAL REAL · '+esc(data.day)+' · LIMA'+(mode==='registrado'?'':mode==='weka'?' · WEKA J48':' · CART JAVA'))+'</small><b>'+num(total)+' eventos</b></div>'+
 '<div class="risk-kpis">'+[...counts,waiting].map((n,i)=>'<div><span>'+['Normal','Sospechoso','Alerta','Sin clasificar'][i]+'</span><strong>'+num(n)+'</strong></div>').join('')+'</div>'+
 '<h2>Eventos SOSPECHOSO o ALERTA por hora del día</h2><p>'+num(flagged)+' eventos para revisión'+(peaks.length?' · Máximo de '+max+' a las '+hourLabels:'')+'</p>'+
 '<div class="risk-scroll"><div class="risk-hours">'+bars+'</div></div><div class="risk-key">Hora de Lima　<span>● Sospechoso</span>　<span>● Alerta</span></div>'+
 (!models&&mode!=='registrado'?'<p>Predicción experimental sobre señales disponibles. No reemplaza la clasificación registrada.</p>':!models?'<p>Cada registro cuenta una vez. Se prioriza la revisión humana, luego la estimación CART y, si faltan datos, la severidad original. En S2 puedes corregir la clasificación.</p>':'<p>Las barras representan las etiquetas originales del CSV. Cada columna suma los casos de esa hora en todas las fechas simuladas.</p>')+
 '<h3>Distribución por tipo de objeto</h3>'+table(['Tipo','Normal','Sospechoso','Alerta','Total'],[...Object.entries(objects).sort().map(([k,r])=>[k.replaceAll('_',' '),...r,r.reduce((a,b)=>a+b,0)]),['Clasificados',...counts,total-waiting]])+
 '<details><summary>Consultar las 24 horas</summary>'+table(['Hora','Normal','Sospechoso','Alerta','Sin clasificar'],hourly.map((r,i)=>[pad(i)+':00',...r,pending[i]]))+'</details></article>'+(models?comparison(models):'')
}
export function mountRisk(signal){
 const source=$('#riskSource'),day=$('#riskDate'),out=$('#riskReport')
 let serial=0,cache='',mode='registrado',last=null,busy=false
 function draw(data){
  const open=out.querySelector('[data-history-detail]')?.open
  const selected=data.java?.[mode]
  const chart=selected?{...selected,day:data.day}:data
  out.innerHTML=renderHistory(data,table,mode)+paint(chart,selected?mode:'registrado')
  if(open&&out.querySelector('[data-history-detail]'))out.querySelector('[data-history-detail]').open=true
 }
 out.onclick=e=>{
  const btn=e.target.closest('[data-risk-model]')
  if(btn&&last){mode=btn.dataset.riskModel;draw(last)}
 }
 async function load(){
  const request=++serial,real=source.value==='real'
  day.hidden=!real
  busy=true
  let data
  try{data=await api('analytics/riesgo?java=true&source='+source.value+(real&&day.value?'&day='+day.value:''),'GET',undefined,signal)}finally{if(request===serial)busy=false}
  if(signal.aborted||request!==serial)return
  const key=JSON.stringify(data)
  if(cache!==key){last=data;draw(data);cache=key}
  if(real&&!day.value)day.value=data.day
 }
 function changed(){cache='';out.textContent='Cargando eventos…';load()}
 out.textContent='Procesando el historial con CART y Weka J48…'
 source.onchange=day.onchange=changed
 const timer=setInterval(()=>{if(!busy&&source.value!=='simulado')load()},3000)
 signal.addEventListener('abort',()=>clearInterval(timer))
 return load()
}
