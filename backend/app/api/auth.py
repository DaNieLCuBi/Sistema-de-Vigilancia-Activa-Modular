import time, threading
from collections import defaultdict,deque
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from ..core.security import current, issue, verify, hash_password, nonce
from ..database.db import query

router=APIRouter(prefix='/api/auth')
attempts=defaultdict(deque)
lock=threading.Lock()
dummy=hash_password(nonce())

class Login(BaseModel):
    name:str=Field(min_length=1,max_length=60)
    password:str=Field(max_length=72)

@router.post('/login')
def login(body:Login, request:Request):
    with lock:
        q=attempts[request.client.host]
        while q and q[0]<time.monotonic()-60:
            q.popleft()
        if len(q)>=15:
            raise HTTPException(429,'Espera un minuto')
        q.append(time.monotonic())
    rows=query('SELECT * FROM users WHERE name=:n',n=body.name)
    if len(body.password.encode())>72 or not verify(body.password, rows[0]['password'] if rows else dummy) or not rows:
        raise HTTPException(401,'Usuario o contraseÃ±a incorrectos')
    u=rows[0]
    if (u['role']=='AGENTE') != request.url.path.endswith('/agente'):
        raise HTTPException(403,'Utiliza el acceso correspondiente a tu rol')
    if ':' in u['password']:
        from ..core.security import bcrypt
        if bcrypt:
            query('UPDATE users SET password=:p WHERE id=:i AND version=:v',p=hash_password(body.password),i=u['id'],v=u['version'])
    return {'token':issue(u)}

@router.get('/me')
def me(u=Depends(current)):
    return {k:u[k] for k in ('id','name','role','manual')}

@router.post('/renew')
def renew(u=Depends(current)):
    if u['role']!='OPERADOR':
        raise HTTPException(403)
    return {'token':issue(u)}

@router.post('/logout')
def logout(u=Depends(current)):
    query('UPDATE users SET version=:v WHERE id=:i',v=nonce(),i=u['id'])


@router.post('/agente')
def agent_login(body:Login,request:Request):
    return login(body,request)
