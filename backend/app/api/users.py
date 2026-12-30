from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from ..core.security import admin, nonce, hash_password
from ..database.db import transaction,query

router=APIRouter(prefix='/api/users',dependencies=[Depends(admin)])

class Account(BaseModel):
    name:str=Field(pattern=r'^[a-zA-Z0-9_.-]{2,60}$')
    password:str=''
    role:Literal['ADMIN','FUNCIONARIO','OPERADOR','AGENTE']
    manual:bool=False
    cameras:list[int]=[]
    control:list[int]=[]

@router.get('')
def users():
    result=query('SELECT id,name,role,manual FROM users ORDER BY id')
    for u in result:
        p=query('SELECT cid,control FROM permissions WHERE uid=:i',i=u['id'])
        u.update(cameras=[r['cid'] for r in p],control=[r['cid'] for r in p if r['control']])
    return result

def protect(run,uid,actor,role=None):
    rows=run('SELECT role FROM users WHERE id=:i',i=uid)
    if not rows:
        raise HTTPException(404)
    if rows[0]['role']=='ADMIN' and role!='ADMIN' and (uid==actor['id'] or len(run("SELECT id FROM users WHERE role='ADMIN'"))==1):
        raise HTTPException(409,'Conserva tu acceso de administrador')

@router.post('')
def create(body:Account,actor=Depends(admin)):
    return save(None,body,actor)

@router.put('/{uid}')
def save(uid:int,body:Account,actor=Depends(admin)):
    if (uid is None or body.password) and not 12<=len(body.password.encode())<=72:
        raise HTTPException(422,'Contraseña de 12 a 72 bytes')
    password=hash_password(body.password) if body.password else None
    with transaction() as run:
        if run('SELECT id FROM users WHERE name=:n AND id<>:i',n=body.name,i=uid or -1):
            raise HTTPException(409,'Usuario ocupado')
        params=dict(n=body.name,r=body.role,m=int(body.manual),v=nonce(),p=password)
        if uid is None:
            uid=run('INSERT INTO users(name,role,manual,version,password) VALUES (:n,:r,:m,:v,:p) RETURNING id',**params)[0]['id']
        else:
            protect(run,uid,actor,body.role)
            run('UPDATE users SET name=:n,role=:r,manual=:m,version=:v,password=COALESCE(:p,password) WHERE id=:i',i=uid,**params)
            run('DELETE FROM permissions WHERE uid=:i',i=uid)
        for cid in set(body.cameras):
            if not run('SELECT id FROM cameras WHERE id=:i',i=cid):
                raise HTTPException(422,'Cámara inexistente')
            run('INSERT INTO permissions VALUES (:i,:c,:a)',i=uid,c=cid,a=int(body.role=='FUNCIONARIO' and cid in body.control))
    return {'id':uid}

@router.delete('/{uid}')
def delete(uid:int,actor=Depends(admin)):
    with transaction() as run:
        protect(run,uid,actor)
        run('DELETE FROM users WHERE id=:i',i=uid)
