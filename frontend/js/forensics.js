import {$,api,esc} from './api.js'

const labels={opencv:'OpenCV · Inspección de imagen',yolo11n:'YOLO11n · Objetos',pose_estatico:'YOLO11n Pose · Imagen estática',gemini:'Gemini · Análisis externo',yolo_world_opcional:'YOLO-World · Diagnóstico',experimental_armas:'Armas · Experimental (cuarentena · 0.65)',experimental_casco:'Casco · Experimental',experimental_placas:'Placas · Experimental'}
const classes={person:'Persona',car:'Automóvil',motorcycle:'Motocicleta',truck:'Camión',bus:'Autobús',bicycle:'Bicicleta',knife:'Cuchillo',helmet:'Casco','no-helmet':'Sin casco','license plate':'Placa',numberplate:'Placa',handgun:'Arma corta',gun:'Arma de fuego','cell phone':'Teléfono móvil',backpack:'Mochila'}
const lima=new Intl.DateTimeFormat('es-PE',{timeZone:'America/Lima',dateStyle:'medium',timeStyle:'medium',hourCycle:'h23'})

function findings(result,model){
 const lines=[]
 if(model==='opencv'){
  const [height,width]=result.dimensiones||[]
  lines.push('OpenCV inspeccionó la imagen. Esta opción no busca personas, cascos ni armas.')
  if(width&&height)lines.push('Área analizada de '+width+' × '+height+' píxeles.')
  if(Number.isFinite(result.brillo))lines.push('Brillo medio de '+result.brillo.toLocaleString('es-PE')+' en una escala de 0 a 255.')
 }else if(model==='gemini'){
  lines.push(result.informe||'No hay un informe visual disponible.')
  const helmet={SI:'Posible casco visible',NO:'Posible ausencia de casco'}[result.borrador?.casco_peaton]
  if(helmet)lines.push(helmet+' · Borrador por verificar.')
 }else{
  const items=result.candidatos
  if(!Array.isArray(items))lines.push('El modelo no entregó información de detecciones.')
  else if(!items.length)lines.push('El modelo no encontró coincidencias en la región analizada. Esto no descarta objetos fuera de su cobertura.')
  else{
   const groups=new Map()
   for(const c of items){
    const name=Object.hasOwn(classes,c.clase)?classes[c.clase]:String(c.clase||'Objeto por confirmar')
    const group=groups.get(name)||{count:0,score:null}
    group.count++
    if(Number.isFinite(c.confianza))group.score=Math.max(group.score??0,c.confianza)
    groups.set(name,group)
   }
   for(const [name,g] of groups){
    lines.push(name+' · '+g.count+(g.count===1?' coincidencia':' coincidencias')+
     (g.score===null?'':' · Confianza máxima '+Math.round(g.score*100)+' %'))
   }
   lines.push('Comprueba las coincidencias en la imagen original antes de tomar una decisión.')
  }
  if(model==='pose_estatico')lines.push(result.limite||'Una foto no confirma una pelea ni una trayectoria.')
  if(model==='yolo11n')lines.push('El modelo general no verifica casco integral ni arma de fuego.')
 }
 return lines.map(line=>'<li>'+esc(line)+'</li>').join('')
}

export function renderRun(out,run,doc){
 const record=run.registro||{},p=record.parametros||{},model=p.modelo||run.model
 const ready=run.state==='REVISION_HUMANA'&&!!record.resultado
 const status=ready?'Requiere revisión humana':run.state==='INTERRUMPIDA'?'Interrumpida':'No se completó'
 const date=new Date(record.fecha||run.created||'')
 const region=p.zona==='completa'?'Completa':p.zona?'Recorte · '+p.zona:'Sin dato'
 const fields=[['Estado',status],['Modelo utilizado',labels[model]||model||'Sin dato'],['Región analizada',region],
  ['Fecha y hora · Lima',Number.isNaN(+date)?'Sin dato':lima.format(date)],['Mejora de contraste',p.filtro==null?'Sin dato':p.filtro?'Sí':'No']]
 const hashes=[['Evidencia original',record.evidence_hash_sha256||doc.evidence_hash_sha256],['Corrida',run.digest]]
 const verified=doc.integridad==='VERIFICADA'&&(!record.evidence_hash_sha256||record.evidence_hash_sha256===doc.evidence_hash_sha256)
 out.innerHTML='<div class="fr-title"><h3>Evento #'+esc(run.event_id??doc.event_id)+'</h3><span>Experimental</span></div>'+
  '<dl>'+fields.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl>'+
  '<h4>Hallazgos</h4><ul>'+(ready?findings(record.resultado,model):'<li>'+esc(record.error||'No hay resultados para evaluar. Solicita una nueva corrida.')+'</li>')+'</ul>'+
  '<h4>Custodia · SHA-256</h4>'+(verified?'':'<p class="fr-warning">Integridad del original sin verificar. Detén la revisión y avisa al administrador.</p>')+
  hashes.map(([k,h],i)=>'<div class="fr-hash"><span>'+k+'</span>'+(/^[a-f0-9]{64}$/i.test(h)?
   '<code title="'+h+'">'+h.slice(0,12)+'…'+h.slice(-10)+'</code><button type="button" data-copy="'+i+'" aria-label="Copiar SHA-256 de '+k+'">Copiar</button>':'<span>Sin huella disponible</span>')+'</div>').join('')+
  '<p>El reanálisis conserva el original y no modifica el dataset validado.</p>'+
  '<details><summary>Ver detalle técnico (JSON)</summary><pre></pre></details>'
 out.querySelector('pre').textContent=JSON.stringify(run,null,2)
 for(const btn of out.querySelectorAll('[data-copy]'))btn.onclick=async()=>{
  const hash=hashes[btn.dataset.copy][1]
  try{
   await navigator.clipboard.writeText(hash)
   btn.textContent='Copiado'
   setTimeout(()=>{btn.textContent='Copiar'},1800)
  }catch{
   const code=btn.previousElementSibling
   code.textContent=hash
   window.getSelection()?.selectAllChildren(code)
   btn.textContent='Copia manual'
  }
 }
}

export async function mountForensics(signal){
 const el=document.createElement('article')
 $('#liveStats').before(el)
 el.innerHTML='<h2>Reanálisis forense · Experimental</h2><p>Cargando opciones…</p>'
 const options=await api('forense/opciones','GET',undefined,signal)
 if(signal.aborted)return
 el.innerHTML='<h2>Reanálisis forense · Experimental</h2><p>Solo ADMIN · Indica el número del evento de S2. No se cambia el original ni el dataset. Una foto no confirma una pelea o un gesto en movimiento.</p>'+
 '<p>'+options.disco.libres_mb+' MB libres · Revisión de conservación a los '+options.disco.retencion_dias+' días'+(options.disco.alerta?' · Espacio bajo':'')+'</p>'+
 '<form><div class="actions"><label>Evento # <input name="eid" required min="1" type="number"></label><label>Modelo <select name="modelo">'+options.modelos.map(m=>'<option value="'+esc(m)+'">'+esc(labels[m]||m)+'</option>').join('')+'</select></label>'+
 '<label>Región <select name="zona"><option>completa</option><option>persona</option><option>cabeza</option><option>manos</option></select></label><label><input type="checkbox" name="filtro"> Mejorar contraste</label></div>'+
 '<label hidden>Recorte relativo (x, y, ancho, alto de 0 a 1)<input name="coords" placeholder="0.2,0.1,0.4,0.3"></label>'+
 '<label hidden><input name="externo" type="checkbox"> Autorizo enviar esta imagen a Gemini para esta corrida</label>'+
 '<div class="actions"><button class="primary">Reanalizar evidencia</button><button type="button">Exportar expediente JSON</button></div></form><p role="status"></p><section class="fr-result" aria-label="Resultado del reanálisis"></section>'
 const form=el.querySelector('form'),f=form.elements,msg=el.querySelector('[role=status]'),out=el.querySelector('.fr-result')
 f.zona.onchange=()=>f.coords.parentElement.hidden=f.zona.value==='completa'
 f.modelo.onchange=()=>{f.externo.checked=false;f.externo.parentElement.hidden=f.modelo.value!=='gemini'}
 form.onsubmit=async ev=>{
  ev.preventDefault()
  const path='forense/'+f.eid.value,btn=form.querySelector('button')
  btn.disabled=true
  f.eid.readOnly=true
  out.textContent=''
  msg.textContent='En cola…'
  try{
   const body={modelo:f.modelo.value,zona:f.zona.value,filtro:f.filtro.checked,autorizar_externo:f.externo.checked,
     roi:f.zona.value==='completa'?null:f.coords.value.split(',').map(Number)}
   f.externo.checked=false
    if(f.modelo.value==='experimental_armas'){
     const r=await api('alerts/'+f.eid.value+'/evaluar-armas-experimental','POST',{},signal)
     const operator=r.declaracion_operador||{}
     out.innerHTML='<p><b>'+esc(r.estado)+'</b></p><p>Umbral usado: '+esc(r.umbral)+'. '+esc(r.advertencia)+'</p>'+
       (r.detecciones.length?r.detecciones.map(d=>'<p>'+esc(d.clase)+' · confianza '+esc(d.confianza)+' · caja '+esc(d.caja.join(', '))+'</p>').join(''):'<p>Sin detecciones al umbral 0,65.</p>')+
       '<p><b>Declaración del operador</b> · Presencia: '+esc(operator.presencia_arma_operador||'Sin declaración')+' · Gesto: '+esc(operator.gesto_arma_operador||'Sin declaración')+'</p>'+
       '<p><b>Jerarquía humana:</b> '+esc(r.jerarquia_humana)+'</p>'
     msg.textContent='Pre-evaluación experimental · Revisión humana requerida'
     return
    }
   const {run_id}=await api(path,'POST',body,signal)
   for(let i=0;i<90&&!signal.aborted;i++){
    await new Promise(resolve=>setTimeout(resolve,1000))
    if((await api(path+'/estado/'+run_id,'GET',undefined,signal)).state==='EN_COLA')continue
    const data=await api(path+'/expediente','GET',undefined,signal)
    const run=data.corridas.find(r=>r.id===run_id)
    if(run?.state==='EN_COLA')continue
    if(!run)throw Error('No se encontró la versión solicitada.')
    msg.textContent=run.state==='REVISION_HUMANA'?'Resultado experimental · Requiere revisión humana':'No se completó la corrida'
    renderRun(out,run,data)
    return
   }
   msg.textContent='Consulta la versión en el expediente.'
  }catch(e){msg.textContent=e.message}finally{btn.disabled=false;f.eid.readOnly=false}
 }
 f.eid.oninput=()=>{out.textContent='';msg.textContent=''}
 form.querySelector('[type=button]').onclick=async()=>{
  if(!form.reportValidity())return
  const doc=await api('forense/'+f.eid.value+'/expediente','GET',undefined,signal)
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:'application/json'}))
  a.download='vigia-'+doc.event_id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
 }
}
