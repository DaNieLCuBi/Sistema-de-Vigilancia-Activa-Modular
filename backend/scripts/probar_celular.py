import re
import shutil
import subprocess
import urllib.request

def main():
    exe=shutil.which('cloudflared')
    if not exe:
        print('No se encuentra cloudflared en PATH.')
        return
    base='http://127.0.0.1:8766'
    try:
        with urllib.request.urlopen(base+'/app-ciudadana.html',timeout=4) as r:
            assert b'app-ciudadana.js' in r.read()
    except (OSError,AssertionError):
        print('Primero ejecuta iniciar_pmv.bat y espera a que abra el panel.')
        return
    try:
        req=urllib.request.Request(base+'/dashboard.html',headers={'Host':'prueba.trycloudflare.com'})
        with urllib.request.urlopen(req,timeout=4):
            print('Reinicia iniciar_pmv.bat para actualizar el servidor.')
            return
    except urllib.error.HTTPError as exc:
        if exc.code!=404:
            raise
    except (OSError,AssertionError):
        print('Primero ejecuta iniciar_pmv.bat y espera a que abra el panel.')
        return
    print('Portal temporal publico. Cierra con Ctrl+C al terminar la prueba.',flush=True)
    with subprocess.Popen([exe,'tunnel','--url',base],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace') as proc:
        try:
            for line in proc.stdout:
                match=re.search(r'https://[a-z0-9-]+\.trycloudflare\.com',line)
                if match:
                    print('\nCELULAR / PWABUILDER\n'+match.group()+'/app-ciudadana.html\n',flush=True)
                elif 'ERR' in line:
                    print(line.strip())
        except KeyboardInterrupt:
            pass
        finally:
            if proc.poll() is None:
                proc.terminate()

if __name__=='__main__':
    main()
