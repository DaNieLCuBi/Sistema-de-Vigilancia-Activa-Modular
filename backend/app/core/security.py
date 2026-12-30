import os, secrets, hmac, hashlib, time, json, base64
from fastapi import Depends, HTTPException, Request
from ..database.db import query

nonce = lambda: secrets.token_hex(16)
production = bool(os.getenv('PRODUCTION'))
secret = os.getenv('JWT_SECRET', '' if production else secrets.token_hex(32))
if len(secret)<32:
    raise RuntimeError('JWT_SECRET requiere al menos 32 caracteres')
try:
    import bcrypt, jwt
except ImportError:
    if production:
        raise
    bcrypt = jwt = None

def hash_password(pwd):
    if bcrypt:
        return bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode()
    salt = nonce()
    return salt+':'+derive(pwd,salt)

def derive(pwd,salt):
    return hashlib.scrypt(pwd.encode(),salt=salt.encode(),n=32768,r=8,p=3,maxmem=67108864).hex()

def verify(pwd,stored):
    if stored.startswith('$2'):
        return bool(bcrypt and bcrypt.checkpw(pwd.encode(),stored.encode()))
    salt, expected = stored.split(':')
    return hmac.compare_digest(expected,derive(pwd,salt))

def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()

def sign(data):
    return b64(hmac.digest(secret.encode(),data.encode(),'sha256'))

def issue(u):
    data = dict(sub=str(u['id']),v=u['version'],exp=int(time.time())+3600)
    if jwt:
        return jwt.encode(data,secret,algorithm='HS256')
    tok = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.'+b64(json.dumps(data).encode())
    return tok+'.'+sign(tok)

def resolve(token):
    try:
        if jwt:
            data = jwt.decode(token,secret,algorithms=['HS256'])
        else:
            head,body,sig = token.split('.')
            if head!='eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9' or not hmac.compare_digest(sign(head+'.'+body),sig):
                raise ValueError()
            data = json.loads(base64.urlsafe_b64decode(body+'==='))
        if data['exp']<=time.time():
            raise ValueError()
        uid,version = int(data['sub']),data['v']
    except Exception:
        raise HTTPException(401,'Sesión inválida o vencida')
    rows=query('SELECT id,name,role,manual,version FROM users WHERE id=:i AND version=:v',i=uid,v=version)
    if not rows:
        raise HTTPException(401,'Sesión revocada')
    return rows[0]

def current(request:Request):
    user=resolve(request.headers.get('authorization','').removeprefix('Bearer '))
    request.state.actor=user
    return user

def roles(*allowed):
    def guard(u=Depends(current)):
        if u['role'] not in allowed:
            raise HTTPException(403,'Acceso restringido')
        return u
    return guard

admin=roles('ADMIN')
supervisor=roles('ADMIN','FUNCIONARIO')

def access(u,cid,control=False):
    if u['role']=='AGENTE':
        raise HTTPException(403)
    if u['role']=='ADMIN':
        return
    p=query('SELECT control FROM permissions WHERE uid=:i AND cid=:c',i=u['id'],c=cid)
    if not p or (control and (u['role']=='OPERADOR' or not p[0]['control'])):
        raise HTTPException(403,'Cámara restringida')
