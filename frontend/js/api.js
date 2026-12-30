export const $=s=>document.querySelector(s)
export const esc=v=>String(v??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';')
let timeout
export function notify(message){
 const t=$('#toast')||$('#error')
 t.hidden=false;t.textContent=message
 clearTimeout(timeout);timeout=setTimeout(()=>t.hidden=true,5500)
}
export function exit(){sessionStorage.removeItem('jwt'); location.replace('/')}
export async function api(path,method='GET',body,signal){
 const r=await fetch('/api/'+path,{method,signal,headers:{Authorization:'Bearer '+(sessionStorage.jwt||''),'Content-Type':'application/json'},body:JSON.stringify(body)})
 if(r.status===401 && path!=='auth/login')exit()
 if(!r.ok){
  const d=(await r.json().catch(()=>({}))).detail
  throw Error(typeof d==='string'?d:'Verifica los campos y permisos ('+r.status+')')
 }
 if(path.startsWith('video_feed'))return r.body.getReader()
 if(path.startsWith('dataset/csv')||path.startsWith('despacho/')||path.startsWith('snapshot/')||path.endsWith('/image'))return r.blob()
 return r.json()
}
window.addEventListener('unhandledrejection',e=>{if(e.reason.name!=='AbortError')notify(e.reason.message)})
export function modal(title,content,save){
 const d=$('dialog')
 d.innerHTML='<form><div class="row"><h2>'+title+'</h2><button type="button" id="close">×</button></div>'+content+(save?'<button class="primary">Guardar cambios</button>':'')+'</form>'
 $('#close').onclick=()=>d.close()
 d.querySelector('form').onsubmit=async e=>{
  e.preventDefault()
  const b=e.submitter;b.disabled=true
  try{await save(new FormData(e.target));d.close()}catch(err){
   let out=d.querySelector('output')||d.appendChild(document.createElement('output'))
   out.textContent=err.message
  }finally{b.disabled=false}
 }
 d.showModal()
}

