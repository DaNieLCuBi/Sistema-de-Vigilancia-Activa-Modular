"""Local responsive test. Open the displayed URL and check the four results."""
import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
root=Path(__file__).resolve().parents[2]/'frontend'
header=(root/'dashboard.html').read_text(encoding='utf8').split('</header>')[0]
header=header.replace('<body hidden','<body').replace('<nav></nav>','<nav>'+''.join(
    '<button>'+title+'</button>' for title in ('S1 · Monitoreo','S2 · Alertas','S3 · Analítica','Administración'))+'</nav>')
header=header.replace('<button id="engine" hidden></button>','<button id="engine">Motor · GPU CUDA</button>').replace('id="user"></span>','id="user">Administrador · ADMIN</span>')
for file in (root/'css').glob('*.css'):
    header=header.replace('href="/css/'+file.name+'"','href="'+file.as_uri()+'"')
layout=(header+"""</header><main><div class="row"><h1>Comportamientos y alertas</h1><div class="actions"><button>Activar sonido</button><input type="range"></div></div></main>
    <script>
    const b=[...document.querySelectorAll('header button')].map(x=>x.getBoundingClientRect())
    const fits=b.every((r,i)=>r.width>0&&r.left>=0&&r.right<=innerWidth&&b.slice(i+1).every(s=>s.left>=r.right||r.left>=s.right||s.top>=r.bottom||r.top>=s.bottom))
    document.body.dataset.layout=(fits&&document.documentElement.scrollWidth<=innerWidth?'ok':'overflow')+innerWidth
    </script>""")

assets={}
for css in (root/'css').glob('*.css'):
    layout=layout.replace(css.as_uri(),'/'+css.name)
    assets['/'+css.name]=css.read_bytes()
page='<body>'+''.join('<iframe style="width:%dpx;height:320px" srcdoc="%s" onload="this.after(this.contentDocument.body.dataset.layout)"></iframe><br>'%(w,html.escape(layout)) for w in (390,720,960,1366))
assets['/']=page.encode()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path in assets else 404)
        self.send_header('Content-Type',('text/html' if self.path=='/' else 'text/css')+'; charset=utf-8')
        self.end_headers()
        self.wfile.write(assets.get(self.path,b''))

if __name__=='__main__':
    print('http://127.0.0.1:18767/ · Ctrl+C para salir')
    HTTPServer(('127.0.0.1',18767), Handler).serve_forever()
