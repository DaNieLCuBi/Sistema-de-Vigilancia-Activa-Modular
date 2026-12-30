"""Build a disconnected, read-only preview from the actual frontend modules."""
from pathlib import Path
import re
root=Path(__file__).resolve().parents[2]
front=root/'frontend'
html=(front/'dashboard.html').read_text(encoding='utf8')
html=html.replace('<link rel="stylesheet" href="/css/tailwind.css">','')
html=html.replace('<link rel="stylesheet" href="/css/styles.css">','<style>'+(front/'css/styles.css').read_text(encoding='utf8')+'</style>')
html=html.replace('SEM-LIMA-001  /  LIMA, PERÚ','VISTA PREVIA · DATOS SIMULADOS').replace('id="logout">Salir','id="logout">Reiniciar')
def module(name):
    s=(front/'js'/(name+'.js')).read_text(encoding='utf8')
    s=re.sub(r'^import .*$', '',s,flags=re.M)
    return s.replace('export default ','').replace('export ','')
js=module('api').replace('async function api(', 'async function unused(')
js=js[:js.index('async function unused')]+js[js.index('window.addEventListener'):]
js+="""
async function api(path,method='GET'){
 if(method!=='GET')throw Error('Vista previa de solo lectura')
 if(path==='auth/me')return {name:'Demo',role:'ADMIN'}
 if(path==='users')return [{name:'Demo',role:'ADMIN',id:1}]
 if(path==='cameras')return [1,2].map(id=>({id,name:'Señal de prueba 0'+id,status:'Simulación',test:true,fps:0,control:true,settings:{zoom:1,x:.5,y:.5,night:'AUTO',focus:true}}))
 if(path==='analytics')return {level:2,errors:0,cameras:[{scene:{personas:5,motos:2,autos:3},total:{personas:85,motos:35,autos:49}}]}
 if(path.startsWith('alerts'))return [{id:1,camera:'Ejemplo de informe',created:'Simulación',severity:'DEMO',report:'1. Reporte manual · prueba\\n2. Imagen sintética\\n3. Sin evaluación de IA\\n4. Sin acciones requeridas',digest:'No aplica'}]
 throw Error('La vista previa no utiliza servicios del servidor')
}
function stream(id,img){
 const canvas=document.createElement('canvas')
 canvas.width=800;canvas.height=450
 const ctx=canvas.getContext('2d')
 ctx.fillStyle='#111e25';ctx.fillRect(0,0,800,450)
 ctx.strokeStyle='#223945'
 for(let i=0;i<800;i+=40){ctx.strokeRect(i,0,40,450);ctx.strokeRect(0,i,800,40)}
 ctx.beginPath();ctx.arc(200+id*135,225,68,0,Math.PI*2)
 ctx.lineWidth=3;ctx.strokeStyle=id===1?'#5be2bd':'#6daaff';ctx.stroke()
 ctx.fillStyle='#fff';ctx.font='18px monospace';ctx.fillText('TEST  /  0'+id,24,415)
 img.src=canvas.toDataURL()
}
"""
for name in ['monitoring','admin','behavior','analytics']:
    src=module(name)
    if name=='monitoring':src=src[src.index('async function monitoring'):]
    js+=src+chr(10)
js+=module('auth').replace("await import('./'+page+'.js')","{default:({monitoring,admin,behavior,analytics})[page]}").replace("async()=>{try{await api('auth/logout','POST')}finally{exit()}}","()=>location.reload()")
html=html.replace('<script type="module" src="/js/auth.js"></script>','<script>(async()=>{'+js+'})()</script>')
(root/'backend'/'_legacy_respaldo'/'Vista_previa.html').write_text(html,encoding='utf8')

