import {$,api,esc,modal,notify} from './api.js'
const checked=v=>v?' checked':''
const options=(items,value)=>items.map(x=>'<option '+(x===value?'selected':'')+'>'+x+'</option>').join('')
export default async function admin(u,signal){
 async function load(){
  const [users,cams,stats]=await Promise.all(['users','cameras','analytics'].map(p=>api(p)))
  if(signal.aborted)return
  $('#view').innerHTML='<h1>Administración</h1><article class="row"><b>Perfil de Filtrado Operativo</b><select id="level">'+options(stats.profiles.map(p=>p.nombre))+'</select></article><div class="grid"><article id="accounts"><div class="row"><h2>Usuarios</h2><button class="primary">+ Usuario</button></div></article><article id="sources"><div class="row"><h2>Cámaras</h2><button class="primary">+ Cámara</button></div></article></div>'
  $('#level').selectedIndex=stats.level-1
  const info=document.createElement('div')
  info.style.flexBasis='100%'
  $('#level').after(info)
  function describe(i){
   const p=stats.profiles[i]
   const desc=['Reduce avisos breves. Puede omitir eventos cortos.','Recomendado para la operación estándar.','Para auditoría en laboratorio. Aumentan los posibles falsos positivos.'][i]
   info.textContent=desc+' Confianza mínima general '+p.general+' · movimiento '+p.movimiento+' · armas '+p.arma+' · N_CONFIRMAR sin casco '+p.n_confirmar+' cuadros (solo con modelo) · confirmación de evento '+p.frames_evento+' cuadros · espera entre avisos de movimiento '+p.espera_movimiento+' s, arma '+p.espera_arma+' s, pelea '+p.espera_pelea+' s.'
  }
  let selected=stats.level-1
  describe(selected)
  $('#level').onchange=async e=>{
   const el=e.target,i=el.selectedIndex
   el.disabled=true
   try{await api('level/'+(i+1),'PUT');selected=i;describe(i);notify('Perfil actualizado')}
   finally{el.selectedIndex=selected;el.disabled=false}
  }
  const actions=$('#view').appendChild(document.createElement('article'))
  actions.className='actions'
  const delivery=actions.appendChild(document.createElement('span'))
  delivery.id='delivery'
  delivery.textContent='Telegram · '+(stats.telegram?stats.delivery:'Desactivado · '+stats.delivery)
  for(const [op,label] of Object.entries({telegram:stats.telegram?'Desactivar Telegram':'Activar Telegram',history:'Enviar historial a Telegram',reset:'Reiniciar IDs de alertas',counts:'Reiniciar acumulado'})){
   const b=actions.appendChild(document.createElement('button'))
   b.textContent=label
   b.onclick=async()=>{if(confirm('¿'+label+'?')){await api('operations/'+op,'POST');await load();notify('Solicitud aceptada')}}
  }
  const card=$('#integration-card').content.cloneNode(true)
  const form=card.querySelector('form')
  const message=form.querySelector('[role=status]')
  const test=card.querySelector('#test-telegram')
  const show=data=>{
   for(const [name,item] of Object.entries(data)){
    form.elements.namedItem(name).placeholder=item.configured?'Configurado · '+item.masked:'Sin configurar'
   }
  }
  show(await api('admin/credenciales','GET',undefined,signal))
  if(signal.aborted)return
  actions.after(card)
  const news=document.createElement('article')
  actions.before(news)
  news.innerHTML='<div class="row"><h2>Gestión de Noticias</h2><button class="primary">Nueva noticia</button></div>'
  function editor(r={}){
   modal('Comunicado', '<label>Título<input name="titulo" required value="'+esc(r.titulo)+'"></label><label>Resumen<textarea name="resumen" required>'+esc(r.resumen)+'</textarea></label><label>Contenido<textarea name="contenido" required>'+esc(r.contenido)+'</textarea></label><label>Categoría<select name="categoria">'+options(['Seguridad','Obras y Limpieza','Prevención','Alertas Viales'],r.categoria)+'</select></label><label>Imagen HTTPS o local<input name="imagen_url" value="'+esc(r.imagen_url||'/ciudad0.svg')+'"></label><label><input type="checkbox" name="publicado"'+checked(r.publicado)+'> Publicar</label>',async f=>{
    await api(r.id?'noticias/'+r.id:'noticias',r.id?'PUT':'POST',{...Object.fromEntries(f),publicado:f.has('publicado')})
    await load()
   })
  }
  news.querySelector('button').onclick=()=>editor()
  for(const n of await api('noticias/gestion')){
   const line=news.appendChild(document.createElement('div'))
   line.className='row item'
   line.innerHTML='<span>'+esc(n.titulo)+' · '+(n.publicado?'Publicado':'Borrador')+'</span><button>Editar</button><button class="danger">Eliminar</button>'
   line.querySelector('button').onclick=()=>editor(n)
   line.querySelector('.danger').onclick=async()=>{if(confirm('¿Eliminar noticia?')){await api('noticias/'+n.id,'DELETE');await load()}}
  }
  async function submit(probe){
   const changes=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,v.trim()]).filter(([,v])=>v))
   if(probe&&Object.keys(changes).length){message.textContent='Guarda los cambios antes de probar.';return}
   if(!probe&&!Object.keys(changes).length){message.textContent='Ingresa al menos un valor nuevo.';return}
   const buttons=form.querySelectorAll('button')
   buttons.forEach(b=>b.disabled=true)
   message.textContent=probe?'Enviando prueba…':'Guardando…'
   try{
    if(probe){
     message.textContent=(await api('admin/probar_telegram','POST')).message
    }else{
     show(await api('admin/credenciales','POST',changes))
     form.reset()
     message.textContent='Credenciales actualizadas. Los próximos envíos usarán los nuevos valores.'
    }
   }catch(error){message.textContent=error.message}
   finally{buttons.forEach(b=>b.disabled=false)}
  }
  form.onsubmit=e=>{e.preventDefault();submit(false)}
  test.onclick=()=>submit(true)
  function table(selector,path,rows,edit){
   const node=$(selector)
   node.querySelector('button').onclick=()=>edit({})
   for(const r of rows){
    const row=node.appendChild(document.createElement('div'))
    row.className='row item'
    row.innerHTML='<div>'+esc(r.name)+'<br><small>'+esc(r.role||r.status+' · '+(r.settings?.ubicacion||'Falta ubicación'))+'</small></div><div><button>Editar</button> <button class="danger">Eliminar</button></div>'
    row.querySelector('button').onclick=()=>edit(r)
    row.querySelector('.danger').onclick=async()=>{if(confirm('¿Eliminar '+r.name+'?')){await api(path+'/'+r.id,'DELETE');await load()}}
   }
  }
  table('#accounts','users',users,r=>{
   modal(r.id?'Editar usuario':'Nuevo usuario','<label>Usuario<input name="name" required pattern="[a-zA-Z0-9_.\\-]{2,60}" value="'+esc(r.name)+'"></label><label>Contraseña · 12 a 72 bytes'+(r.id?' (vacía para conservar)':'')+'<input type="password" name="password" autocomplete="new-password" '+(r.id?'':'required')+'></label><label>Rol<select name="role">'+options(['OPERADOR','FUNCIONARIO','AGENTE','ADMIN'],r.role)+'</select></label><label id="manual"><input type="checkbox" name="manual"'+checked(r.manual)+'> Permitir reporte manual</label><div id="perms"><p>Permisos por cámara</p>'+cams.map(c=>'<div class="row">'+esc(c.name)+'<label><input type="checkbox" name="cameras" value="'+c.id+'"'+checked(r.cameras?.includes(c.id))+'> Ver</label><label class="ctrl"><input type="checkbox" name="control" value="'+c.id+'"'+checked(r.control?.includes(c.id))+'> Controlar</label></div>').join('')+'</div>',async f=>{
    await api(r.id?'users/'+r.id:'users',r.id?'PUT':'POST',{...Object.fromEntries(f),manual:f.has('manual'),cameras:f.getAll('cameras').map(Number),control:f.getAll('control').map(Number)})
    await load()
   })
   const role=$('[name=role]')
   role.onchange=()=>{
    $('#manual').hidden=role.value!=='OPERADOR'
    $('#perms p').textContent=role.value==='AGENTE'?'Marca las cámaras cuyas alertas recibirá este agente. El acceso es con usuario y contraseña.':'Permisos por cámara'
    $('#perms').hidden=role.value==='ADMIN'
    document.querySelectorAll('.ctrl').forEach(el=>el.hidden=role.value!=='FUNCIONARIO')
   };role.onchange()
  })
  table('#sources','cameras',cams,r=>{
   const o=r.settings||{enabled:true,pose:true}
   modal(r.id?'Editar cámara':'Nueva cámara','<label>Nombre<input required name="name" value="'+esc(r.name)+'"></label><label>Fuente '+(r.id?'· vacía para conservar':'')+'<input name="source" autocomplete="off" placeholder="0, rtsp://…, archivo.mp4 o test:1" '+(r.id?'':'required')+'></label><button type="button" id="discover">Buscar USB</button><div id="devices"></div><label><input type="checkbox" name="enabled"'+checked(o.enabled)+'> Cámara activa</label><label>Sistema operativo de cámara<select name="modo">'+options(['Sistema 1 · Tránsito','Sistema 2 · Pose'],o.pose?'Sistema 2 · Pose':'Sistema 1 · Tránsito')+'</select></label><label>Dirección, cruce y distrito<input required minlength="4" maxlength="180" name="ubicacion" placeholder="Av. principal con calle, distrito" value="'+esc(o.ubicacion)+'"></label><button type="button" id="camGPS">Usar mi GPS si estoy junto a la cámara</button><small id="gpsInfo">Si estás en la central, ingresa las coordenadas de la cámara manualmente.</small><label>Latitud<input required name="lat"  type="number" step="any" min="-90" max="90" value="'+esc(o.lat)+'"></label><label>Longitud<input required name="lon" type="number" step="any" min="-180" max="180" value="'+esc(o.lon)+'"></label><label>Distancia calibrada en metros (opcional)<input name="distancia_m" type="number" min="0.01" max="1000" step="any" value="'+esc(o.distancia_m)+'"></label><small>Solo tránsito lateral con zoom 1×. Mide en el carril la distancia entre las líneas verticales a 1/3 y 2/3 del ancho. Deja vacío si no se conoce.</small><label>Polígonos ROI · coordenadas de 0 a 1<textarea name="roi">'+esc(JSON.stringify(o.roi||[]))+'</textarea></label><p>Ejemplo [[[0,0],[1,0],[0.5,1]]]</p>',async f=>{
    await api(r.id?'cameras/'+r.id:'cameras',r.id?'PUT':'POST',{name:f.get('name'),source:f.get('source'),settings:{...o,distancia_m:f.get('distancia_m')||null,ubicacion:f.get('ubicacion'),lat:f.get('lat')||null,lon:f.get('lon')||null,enabled:f.has('enabled'),pose:f.get('modo').startsWith('Sistema 2'),roi:JSON.parse(f.get('roi'))}})
    await load()
   })
   $('#camGPS').onclick=()=>{
    const info=$('#gpsInfo')
    info.textContent='Buscando ubicación…'
    if(!navigator.geolocation){info.textContent='Ingresa las coordenadas manualmente.';return}
    navigator.geolocation.getCurrentPosition(({coords:c})=>{
     if(!info.isConnected)return
     $('[name=lat]').value=c.latitude
     $('[name=lon]').value=c.longitude
     info.textContent='Precisión ±'+Math.ceil(c.accuracy)+' m. Verifica el punto antes de guardar.'
    },()=>info.textContent='Sin GPS. Ingresa las coordenadas manualmente.',{enableHighAccuracy:true,timeout:10000})
   }
   $('#discover').onclick=async()=>{
    const el=$('#devices');el.textContent='Buscando…'
    const devices=await api('cameras/discover')
    el.textContent=Object.keys(devices).length?'':'Sin dispositivos detectados'
    for(const [id,name] of Object.entries(devices)){
     const b=el.appendChild(document.createElement('button'));b.type='button';b.textContent=id+' · '+name
     b.onclick=()=>{$('[name=source]').value=id;$('[name=name]').value=name}
    }
   }
  })
 }
 await load()
 const timer=setInterval(async()=>{
  const status=await api('estado','GET',undefined,signal)
  const el=$('#delivery')
  if(el)el.textContent='Telegram · '+(status.telegram_enabled?'':'Desactivado · ')+status.telegram
 },5000)
 signal.addEventListener('abort',()=>clearInterval(timer))
}

