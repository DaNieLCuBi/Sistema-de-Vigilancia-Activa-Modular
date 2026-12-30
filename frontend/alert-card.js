// Same language and safety checks in S2 and the authenticated field console.
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
const unit=(v,suffix)=>v==null?'Sin dato':Number(v).toLocaleString('es-PE')+suffix
const yesNo=v=>v==='SI'?'Sí':v==='NO'?'No':'Sin confirmar'
const types={MOTO:'Motocicleta',AUTO:'Automóvil',PEATON:'Peatón',GRUPO_PERSONAS:'Grupo de personas',OTRO:'Tipo por confirmar'}
const plates={VISIBLE:'Visible',CUBIERTA:'Cubierta',SEMICUBIERTA:'Parcialmente cubierta',SIN_PLACA:'Sin placa',NA:'No corresponde'}
const levels={SOSPECHOSO:'Requiere revisión',ALERTA:'Alerta prioritaria',NORMAL:'Sin alerta de riesgo'}

export function alertCard(r,mobile=false){
 const f=r.observaciones||{},citizen=!r.cid
 const risk=r.nivel_riesgo||r.nivel||r.auto_nivel
 const type=f.tipo_objeto
 const priority=levels[risk]||'Por verificar'
 const date=new Date(r.created).toLocaleString('es-PE',{timeZone:'America/Lima',weekday:'long',day:'numeric',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'})
 const time=date+' · Hora de Lima'
 const percent=f.confianza!=null&&f.confianza>=0&&f.confianza<=1?Math.round(f.confianza*100)+' %':null
 const point=r.lat!=null&&r.lon!=null
 // Broad sanity check for this Lima pilot. It does not verify the street address.
 const plausible=point&&r.lat>=-13.5&&r.lat<=-10.5&&r.lon>=-78.5&&r.lon<=-75.5
 const coords=plausible?Number(r.lat)+','+Number(r.lon):''
 const location=r.ubicacion||(citizen?'Ubicación enviada por el ciudadano':'Dirección sin registrar')
 const warning=!point?'Falta la ubicación GPS. Confirma el lugar con la central.':!plausible?'El GPS está fuera de la zona de Lima. Confirma la dirección con la central antes de salir.':r.ubicacion_actual?'Ubicación actual de la cámara. Confirma si estaba aquí cuando se registró el aviso.':''
 const route=mobile&&coords?'<div class="row routes"><a target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination='+coords+'">Google Maps ↗</a><a target="_blank" rel="noopener" href="https://waze.com/ul?ll='+coords+'&navigate=yes">Waze ↗</a></div>':''
 const place='<div class="place"><strong>'+esc(location)+'</strong>'+(warning?'<p class="pointWarning">'+esc(warning)+'</p>':'')+route+'</div>'
 let headline=type && type!=='OTRO'?types[type]:((f.manual?'Reporte manual':f.arma_detectada==='SI'?'Posible arma en escena':'Aviso automático')+' · '+(r.camera||'Cámara '+r.cid))
 const facts=[]
 let action='Revisa la imagen y comprueba si la situación continúa.'
 if(citizen){
  headline=r.categoria||'Reporte ciudadano'
  facts.push(r.descripcion||'La central recibió un aviso ciudadano.','El relato está pendiente de comprobación.')
  action='Contrasta el aviso con la evidencia y coordina la atención con la central.'
 }else{
  if(type==='MOTO'){
   const n=f.ocupantes
   headline=n>0?'Moto con '+n+(n===1?' posible ocupante':' posibles ocupantes'):'Motocicleta detectada'
   const limit=/Exceso pasajeros\s*\((\d+)\/(\d+)\)/i.exec(r.report||'')
   if(limit&&Number(limit[1])===n&&n>Number(limit[2]))facts.push('La cámara estimó '+n+' personas. El sistema estaba configurado para avisar al superar '+limit[2]+'.')
   const helmets=f.cascos_ocupantes||[]
   const withHelmet=helmets.filter(x=>x==='CON CASCO').length
   const without=helmets.filter(x=>x==='SIN CASCO CONFIRMADO').length
   if(!withHelmet&&!without)facts.push('No se pudo confirmar si llevaban casco.')
   else{
    const parts=[]
    if(withHelmet)parts.push(withHelmet+' con casco')
    if(without)parts.push(without+' sin casco')
    const unknown=Math.max(n||0,helmets.length)-withHelmet-without
    if(unknown>0)parts.push(unknown+' sin confirmar')
    facts.push('Según la imagen, hay '+parts.join(', ')+'.')
   }
   action='Revisa la foto y confirma cuántas personas van en la moto y si llevan casco.'
  }
  if(type==='MOTO'||type==='AUTO'){
   if(plates[f.placa])facts.push('Estado de la placa: '+plates[f.placa].toLowerCase()+'.')
   else facts.push(f.placa_detectada==='SI'?'Se detectó una placa, pero no se pudo verificar su estado.':'No se pudo verificar la placa.')
  }
  if(f.agresion==='SI'){
   headline='Posible pelea'
   facts.push('La cámara detectó movimientos compatibles con una pelea. Falta comprobar qué ocurrió.')
   action='Revisa la escena y comunica a la central si alguien necesita ayuda.'
  }
  if(f.arma_detectada==='SI'||f.gesto_arma==='SI'){
   headline=f.arma_detectada==='SI'?'Posible presencia de un arma':'Posible gesto relacionado con un arma'
   facts.push('La detección requiere confirmación.')
   action='Comunica el aviso a la central y sigue el protocolo de seguridad de tu institución.'
  }
  if(!facts.length)facts.push(f.manual?'El personal de monitoreo registró este aviso.':'Revisa la evidencia para confirmar el motivo del aviso.')
  if(percent)facts.push('Confianza de la detección: '+percent+'. No indica la probabilidad de un delito.')
 }
 if(r.estado==='CERRADO')action='El caso ya está cerrado. Consulta el registro de la intervención.'
 const fields=[
  ['Reporte','#'+r.id],['Fecha y hora',time],['Origen',r.camera],['Luz estimada',({DIA:'Día',NOCHE:'Noche'})[f.iluminacion]],
  ['Tipo',types[type]],['Ocupantes',f.ocupantes],['Casco del peatón',yesNo(f.casco_peaton)],
  ['Estado de placa',plates[f.placa]],['Indicio de agresión',yesNo(f.agresion)],['Presencia de arma',yesNo(f.arma_detectada)],['Gesto de arma',yesNo(f.gesto_arma)],
  ['Declaración operador · presencia',yesNo(f.presencia_arma_operador)],['Declaración operador · gesto',yesNo(f.gesto_arma_operador)],
  ['Velocidad estimada',unit(f.velocidad_kmh,' km/h')],['Tiempo observado',unit(f.permanencia_seg,' s')],
  ['Cruces durante el seguimiento (30 min)',f.pasadas_30min],['Confianza del detector',percent],
  ['Clasificación propuesta',r.auto_nivel],['Revisión humana',r.nivel_riesgo||'Sin revisión'],[r.ubicacion_actual?'Coordenadas actuales':'Coordenadas registradas',point?'Latitud '+r.lat+' · Longitud '+r.lon:null]
 ]
 const details='<details class="caseData"><summary>Ver datos del evento e informe original</summary><dl>'+fields.map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v??'Sin dato')+'</dd>').join('')+'</dl><pre>'+esc(r.report)+'</pre></details>'
 const content='<div class="briefFacts">'+facts.map(t=>'<p>'+esc(t)+'</p>').join('')+'</div><p class="nextStep"><b>'+(r.estado==='CERRADO'?'Seguimiento':'Qué hacer')+'</b><br>'+esc(action)+'</p>'
 return {headline:esc(headline),priority:esc(priority),time:esc(time),place,content,details}
}