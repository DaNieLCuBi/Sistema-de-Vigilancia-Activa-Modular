import {esc} from './api.js'

export function renderHistory(data,table,mode){
 const j=data.java
 if(!j)return ''
 if(j.error)return '<article><h2>Historial global · Java no disponible</h2><pre>'+esc(j.error)+'</pre><p>Se muestran los resultados registrados.</p></article>'
 const labels={registrado:'Registro original y revisiones',cart:'CART Java',weka:'Weka J48'}
 const rows=j.eventos
 const groups=new Map()
 const levels=['NORMAL','SOSPECHOSO','ALERTA']
 for(const r of rows){
  const date=r.fecha.slice(0,10),key=JSON.stringify([date,r.origen])
  if(!groups.has(key))groups.set(key,[date,r.origen,0,0,0,0,0])
  const group=groups.get(key),idx=levels.indexOf(r[mode])
  group[idx<0?5:idx+2]++
  group[6]++
 }
 const daily=[...groups.values()].sort((a,b)=>b[0].localeCompare(a[0]))
 const valid=r=>r.cart!=='SIN_DATOS'&&r.weka!=='SIN_DATOS'
 const evaluated=rows.filter(valid)
 const agree=evaluated.filter(r=>r.cart===r.weka).length
 const summary=Object.entries(labels).map(([key,label])=>{
  const d=key==='registrado'?data:j[key]
  return [label,...d.counts,d.pending.reduce((a,b)=>a+b,0),d.total]
 })
 const names={hora:'Hora',iluminacion:'Franja estimada',tipo_objeto:'Objeto',ocupantes:'Ocupantes',casco_peaton:'Casco',placa:'Placa',placa_oculta:'Placa oculta',agresion:'Indicio de pelea',gesto_arma:'Gesto de arma',permanencia_seg:'Permanencia (s)',velocidad_kmh:'Velocidad (km/h)',pasadas_30min:'Cruces en 30 min'}
 const level=v=>v==='SIN_DATOS'?'Sin señales':v||'Por verificar'
 return `<article class="history-java">
 <small>HISTORIAL REAL · ${esc(data.day)} · HORA DE LIMA</small>
 <h2>Comparación de riesgos con Java</h2>
 <p>Se procesaron ${rows.length} expedientes. Los dos modelos emitieron una predicción para ${evaluated.length} y coincidieron en ${agree}. Hay ${rows.filter(r=>r.revisado).length} con revisión humana.</p>
 ${table(['Fuente','Normal','Sospechoso','Alerta','Sin clasificar','Total'],summary)}
 <p>Cada fila analiza los mismos expedientes. Los 3.000 ejemplos simulados se usan para entrenar y no se suman al historial. La coincidencia entre modelos no mide su exactitud en campo.</p>
 <details data-history-detail><summary>Resultados por evento y señales utilizadas (${rows.length})</summary>
 <p>Las variables ausentes quedan sin informar. CART pondera las ramas por el número de ejemplos y J48 maneja los valores faltantes. Si solo hay hora y franja, el resultado queda sin señales.</p>
 ${table(['ID','Fecha en Lima','Origen','Tipo','Registrado','CART','J48','Señales'],rows.map(r=>['#'+r.id,r.fecha.slice(0,19).replace('T',' '),r.origen,r.tipo,level(r.registrado)+(r.revisado?' · revisado':''),level(r.cart),level(r.weka),Object.entries(r.variables).filter(([,v])=>v!=='').map(([k,v])=>names[k]+' '+v).join(' · ')]))}
 </details>
 <div class="actions" aria-label="Fuente para los gráficos de riesgo">${Object.entries(labels).map(([key,label])=>`<button data-risk-model="${key}" aria-pressed="${mode===key}" class="${mode===key?'primary':''}">${label}</button>`).join('')}</div>
 <small>Los botones cambian los gráficos de abajo. S2 y las decisiones de campo se conservan.</small>
 <h3>Acumulado por día y origen · ${labels[mode]}</h3>
 ${table(['Fecha','Origen','Normal','Sospechoso','Alerta','Sin clasificar','Total'],daily)}
 </article>`
}
