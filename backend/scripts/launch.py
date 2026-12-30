import os, sys, webbrowser, threading, time
from pathlib import Path
from getpass import getpass
import uvicorn

base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
if not (base/'node.db').exists() and not os.getenv('ADMIN_PASSWORD') and not os.getenv('DATABASE_URL'):
    os.environ['ADMIN_PASSWORD']=getpass('Crea la clave de admin (12 a 72 bytes): ')
server=uvicorn.Server(uvicorn.Config('app.main:app',host='127.0.0.1',port=8766,access_log=False))
def open_browser():
    while not server.started:
        time.sleep(.2)
    webbrowser.open('http://127.0.0.1:8766/')
threading.Thread(target=open_browser,daemon=True).start()
server.run()
