import os,re
from fastapi.responses import RedirectResponse, Response
from contextlib import asynccontextmanager
from fastapi import FastAPI,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .api import auth,users,cameras,monitoring,admin,citizen,news,dispatch,risk,java_lab,dataset,forensics
from .database.db import init
from .core.config import BASE
from .services.camera_manager import manager

@asynccontextmanager
async def lifespan(app):
    init()
    from .database.db import query
    query("UPDATE forensic_runs SET state='INTERRUMPIDA' WHERE state='EN_COLA'")
    manager.start(cameras.Options().model_dump_json())
    try:
        yield
    finally:
        manager.close()

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('FRONTEND_ORIGIN','').split(','),allow_methods=['GET','PUT','DELETE','PATCH','POST'],allow_headers=['Authorization','Content-Type'])

@app.middleware('http')
async def headers(request:Request,call_next):
    if (request.url.hostname or '').lower().endswith('.trycloudflare.com'):
        path=request.url.path
        if path=='/':
            return RedirectResponse('/app-ciudadana.html')
        if not re.fullmatch(r'/(?:app-ciudadana[.](?:html|js)|alert-card[.]js|styles-pwa[.]css|manifest[.]json|sw[.]js|portal[.]png|pwa-(?:192|512)[.]png|ciudad[0-3][.]svg|api/(?:noticias|ciudadano/(?:contactos|reportar)|auth/(?:agente|logout)|despacho(?:/push|/[0-9]+/(?:foto|tomar|cerrar))?))',path):
            return Response(status_code=404)
    res=await call_next(request)
    if request.url.path.startswith('/api/') and (request.method!='GET' or any(
            s in request.url.path for s in ('forense','csv','/alerts','/foto','/snapshot','/admin/','/video_feed','/dataset','/despacho','/analytics'))):
        from .core.clock import local
        from .database.db import query
        from starlette.concurrency import run_in_threadpool
        user=getattr(request.state,'actor',{})
        route=getattr(request.scope.get('route'),'path','/api/desconocida')
        params=request.path_params
        for key,val in params.items():
            if isinstance(val,int):
                route=route.replace('{'+key+'}',str(val))
        await run_in_threadpool(query,'INSERT INTO audit_log(actor,role,at_lima,action,status) VALUES(:a,:r,:t,:q,:s)',
            a=user.get('id'),r=user.get('role'),t=local(),q=request.method+' '+route,s=res.status_code)
    res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; img-src 'self' blob: data: https:; media-src 'self' blob:; connect-src 'self' https://api.open-meteo.com; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'"})
    return res

for api in (auth,users,cameras,monitoring,admin,citizen,news,dispatch,risk,java_lab,dataset,forensics):
    app.include_router(api.router)
app.mount('/',StaticFiles(directory=BASE.parent/'frontend',html=True),name='frontend')
