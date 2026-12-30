import {api,esc} from './api.js'

export function mountSpec(signal){
 const card=document.createElement('details')
 card.className='availability spec'
 card.innerHTML='<summary>ESPECIFICACIÓN TÉCNICA Y ARQUITECTURA DE SOFTWARE · PMV</summary><div></div>'
 document.querySelector('#liveStats').before(card)
 card.ontoggle=async()=>{
  if(!card.open||card.dataset.ready)return
  const target=card.querySelector('div')
  target.textContent='Cargando…'
  const {contenido}=await api('forense/especificacion','GET',undefined,signal)
  let parts=[]
  for(const block of contenido.trim().split(/\n\n+/)){
   const lines=block.split('\n')
   if(block.startsWith('|')){
    const rows=lines.filter(l=>!l.startsWith('|---')).map(l=>l.split('|').slice(1,-1))
    parts.push('<div style="overflow:auto"><table>'+rows.map((cells,i)=>'<tr>'+cells.map(v=>i?'<td>'+esc(v)+'</td>':'<th>'+esc(v)+'</th>').join('')+'</tr>').join('')+'</table></div>')
   }else if(block.startsWith('#'))parts.push('<h2>'+esc(block.replace(/^#+ /,''))+'</h2>')
   else parts.push('<p>'+lines.map(esc).join('<br>')+'</p>')
  }
  target.innerHTML=parts.join('')
  card.dataset.ready='1'
 }
}
