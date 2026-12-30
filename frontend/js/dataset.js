import {$,api,esc,modal,notify} from './api.js'

const binary=['SI','NO']
const categories={
 tipo_objeto:['MOTO','PEATON','AUTO','GRUPO_PERSONAS','OTRO'],
 iluminacion:['DIA','NOCHE'],casco_peaton:binary,placa:['VISIBLE','CUBIERTA','SEMICUBIERTA','SIN_PLACA','NA'],
 agresion:binary,gesto_arma:binary,nivel_riesgo:['NORMAL','SOSPECHOSO','ALERTA']
}
const limits={ocupantes:[100,1],velocidad_kmh:[500,'any'],permanencia_seg:[1e8,'any'],pasadas_30min:[10000,1]}
const titles={tipo_objeto:'Tipo de objeto',iluminacion:'Iluminación',casco_peaton:'Peatón con casco',placa:'Estado de placa',agresion:'Agresión',gesto_arma:'Gesto de arma',nivel_riesgo:'Etiqueta humana de riesgo',ocupantes:'Ocupantes',velocidad_kmh:'Velocidad (km/h)',permanencia_seg:'Permanencia (s)',pasadas_30min:'Pasadas en 30 min'}
function field(k,v){
 const input=categories[k]?'<select name="'+k+'" '+(k==='tipo_objeto'?'required':'')+'><option value="">Sin dato</option>'+categories[k].map(x=>'<option '+(x===v?'selected':'')+'>'+x+'</option>').join('')+'</select>':
 '<input type="number" min="0" max="'+limits[k][0]+'" step="'+limits[k][1]+'" name="'+k+'" value="'+esc(v)+'">'
 return '<label>'+titles[k]+input+'</label>'
}
function ficha(row){
 if(!row)return ''
 const r=row.datos, extras=row.observaciones||{}
 const groups=[
  ['Contexto',[['ID',r.id],['Fecha',r.fecha_hora],['Cámara',r.camara],['Hora',r.hora],['Día',r.dia_semana],['Luz',r.iluminacion]]],
  ['Tránsito',[['Objeto',r.tipo_objeto],['Ocupantes',r.ocupantes],['Casco peatón',r.casco_peaton],['Cascos de ocupantes',extras.cascos_ocupantes?.join(', ')],['Detección de placa',extras.placa_detectada],['Estado de placa',r.placa],['Velocidad (km/h)',r.velocidad_kmh]]],
  ['Comportamiento',[['Indicio de agresión',r.agresion],['Presencia de arma',extras.arma_detectada],['Gesto de arma',r.gesto_arma],['Permanencia (s)',r.permanencia_seg],['Cruces observados (30 min)',r.pasadas_30min]]],
  ['Calidad y revisión',[['Confianza',r.confianza==null?null:(100*r.confianza).toFixed(1)+' %'],['Propuesta automática',row.propuesta],['Etiqueta humana',r.nivel_riesgo]]]
 ]
 return '<div class="dataset-ficha">'+groups.map(([title,items])=>'<section><h4>'+title+'</h4>'+items.map(([key,value])=>'<div>'+key+' <b>'+esc(value??'Sin dato')+'</b></div>').join('')+'</section>').join('')+'</div>'
}
function report(m){
 if(!m)return '<p>Aún no hay entrenamientos propios.</p>'
 return '<h3>Último ensayo · '+esc(m.version)+'</h3><p>'+m.entrenamiento+' ejemplos de entrenamiento y '+m.prueba+' posteriores de prueba. Filas reales y columnas predichas en orden NORMAL, SOSPECHOSO, ALERTA.</p>'+
 Object.entries(m.modelos).map(([name,x])=>'<details><summary>'+esc(name)+' · Exactitud '+x.exactitud+' % · Sensibilidad de ALERTA '+(x.sensibilidad_alerta==null?'sin casos de prueba':x.sensibilidad_alerta+' %')+'</summary><pre>'+x.matriz.map((row,i)=>m.clases[i].padEnd(13)+row.map(n=>String(n).padStart(6)).join('')).join('\n')+'</pre></details>').join('')
}

export function mountDataset(signal){
 const panel=document.createElement('article')
 panel.id='ownDataset'
 panel.innerHTML='<details><summary><strong>Mi dataset · 17 columnas y entrenamiento Java</strong></summary><div id="ownContent"></div></details>'
 $('#javaLab').before(panel)
 const section=panel.querySelector('details'),box=panel.querySelector('#ownContent')
 let serial=0,loading=false,training=false,cache=''
 async function refresh(){
  if(loading||training||!section.open||signal.aborted)return
  loading=true
  const token=++serial
  try{
   const [d,cams]=await Promise.all(['dataset','cameras'].map(p=>api(p,'GET',undefined,signal)))
   const sources=cams.filter(c=>!c.test).map(c=>[c.id,c.name])
   const signature=JSON.stringify([d,sources])
   if(token!==serial||signature===cache||signal.aborted)return
   cache=signature
   const old=box.querySelector('select')?.value
   const scroll=box.querySelector('.risk-table')
   const offset=[scroll?.scrollLeft||0,scroll?.scrollTop||0]
   box.innerHTML=`<h3>Datos propios · Todas las fechas</h3>
   <p>${d.filas.length} registros · ${d.aptos} ejemplos aptos para entrenar. Las celdas vacías son datos desconocidos. Solo las etiquetas humanas se usan como objetivo.</p>
   ${d.filas.length?'<h3>Última ficha guardada</h3>'+ficha(d.filas[0]):''}
   <div class="actions"><select aria-label="Cámara para muestreo">${sources.map(([id,name])=>'<option value="'+id+'">'+esc(name)+'</option>').join('')}</select>
   <button id="sampleNow" ${sources.length?'':'disabled'}>Guardar muestra sin alerta</button>
   <button id="downloadAll">CSV completo</button><button id="downloadClean">CSV validado</button></div>
   <p>La muestra guarda los datos de las trayectorias visibles sin enviar avisos ni fotos. Revisa cada ejemplo antes de etiquetarlo. Los ID negativos identifican muestras independientes.</p>
   <details><summary>Qué mide cada registro</summary><p>La luz se estima por brillo antes del modo nocturno. Los cruces cuentan recorridos entre 1/3 y 2/3 del ancho durante el seguimiento continuo. La velocidad estimada de motos y autos requiere distancia calibrada y zoom 1×. No hay reconocimiento entre cámaras. Revisa manualmente los gestos de arma y las placas ocultas. Los cascos de ocupantes y las detecciones de arma o placa se muestran como observaciones complementarias. La presencia de una placa no confirma su estado.</p></details>
   <div class="risk-table"><table><thead><tr><th>Revisión</th>${d.columnas.map(k=>'<th>'+esc(k)+'</th>').join('')}</tr></thead><tbody>${d.filas.map(({datos:r},i)=>'<tr><td><button data-edit="'+i+'">'+(r.nivel_riesgo?'Editar':'Revisar')+'</button></td>'+d.columnas.map(k=>'<td>'+esc(r[k]??'—')+'</td>').join('')+'</tr>').join('')}</tbody></table></div>
   <h3>Entrenar y evaluar con mis datos</h3>
   <p>Se utiliza aproximadamente el 80 % más antiguo para entrenar y el 20 % más reciente para evaluar. Se excluyen duplicados de evidencia y registros sin etiqueta o sin señales. El entrenamiento es experimental y no cambia las alertas.</p>
   <p>${esc(d.motivos.join(' '))}</p>
   <button class="primary" id="trainReal" ${d.motivos.length?'disabled':''}>Entrenar CART y Weka J48</button>
   <div id="trainResult">${report(d.ultimo)}</div>`
   if(sources.some(([id])=>String(id)===old))box.querySelector('select').value=old
   box.querySelector('.risk-table').scrollTo(...offset)
   box.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>{
    const row=d.filas[Number(b.dataset.edit)],r=row.datos
    modal('Revisar muestra #'+r.id,'<p>'+esc(r.camara)+' · '+esc(r.fecha_hora)+'</p><p>Solo para entrenamiento. La revisión de S2 se conserva. Deja sin dato lo que no puedas confirmar.</p>'+ficha(row)+'<div id="sampleProof"></div><div class="sampleFields">'+Object.keys(titles).map(k=>field(k,r[k])).join('')+'</div>',async f=>{
     const body=Object.fromEntries([...f].map(([k,v])=>[k,v===''?null:limits[k]?Number(v):v]))
     await api('dataset/revision/'+r.id,'PUT',body)
     cache='';await refresh()
    })
    const proof=$('#sampleProof')
    if(r.id>0)api('alerts/'+r.id+'/image','GET',undefined,signal).then(blob=>{
     if(!proof.isConnected)return
     const url=URL.createObjectURL(blob),el=document.createElement(blob.type==='video/mp4'?'video':'img')
     el.src=url;el.controls=true;el.alt='Evidencia de la muestra';proof.append(el)
     proof.closest('dialog').addEventListener('close',()=>URL.revokeObjectURL(url),{once:true})
    }).catch(()=>proof.textContent='Evidencia no disponible')
   })
   $('#sampleNow').onclick=async()=>{
    const result=await api('dataset/muestra/'+box.querySelector('select').value,'POST',{})
    notify(result.nuevas+' muestras nuevas');await refresh()
   }
   for(const [id,valid] of [['downloadAll',false],['downloadClean',true]])$('#'+id).onclick=async()=>{
    const url=URL.createObjectURL(await api('dataset/csv?validado='+valid))
    const a=document.createElement('a');a.href=url;a.download=valid?'vigia_validado.csv':'vigia_completo.csv';a.click()
    setTimeout(()=>URL.revokeObjectURL(url),3000)
   }
   $('#trainReal').onclick=async e=>{
    const btn=e.target
    training=true;btn.disabled=true;$('#trainResult').textContent='Entrenando y evaluando en Java…'
    try{const result=await api('dataset/entrenar','POST',{});if(panel.isConnected)box.querySelector('#trainResult').innerHTML=report(result)}
    catch(err){box.querySelector('#trainResult').textContent=err.message}
    finally{training=false;btn.disabled=false}
   }
  }finally{loading=false}
 }
 section.ontoggle=refresh
 const timer=setInterval(refresh,5000)
 signal.addEventListener('abort',()=>clearInterval(timer))
}