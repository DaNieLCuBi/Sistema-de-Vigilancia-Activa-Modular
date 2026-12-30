from datetime import datetime,timezone
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException
from pydantic import BaseModel,Field
from ..database.db import query
from ..core.security import admin
router=APIRouter(prefix='/api/noticias')
class News(BaseModel):
    titulo:str=Field(min_length=2,max_length=150)
    resumen:str=Field(min_length=2,max_length=400)
    contenido:str=Field(min_length=2,max_length=10000)
    categoria:Literal['Seguridad','Obras y Limpieza','Prevención','Alertas Viales']
    imagen_url:str=Field('/ciudad0.svg',pattern=r'^(https://[^\s]+|/ciudad[0-3]\.svg)$',max_length=1000)
    publicado:bool=False

@router.get('')
def public():
    return query('SELECT id,titulo,resumen,contenido,categoria,imagen_url,fecha_creacion FROM news WHERE publicado=1 ORDER BY id DESC')

@router.get('/gestion',dependencies=[Depends(admin)])
def manage():
    return query('SELECT * FROM news ORDER BY id DESC')

@router.post('')
def create(body:News,u=Depends(admin)):
    return query('INSERT INTO news(titulo,resumen,contenido,categoria,imagen_url,publicado,fecha_creacion,autor_id) VALUES (:titulo,:resumen,:contenido,:categoria,:imagen_url,:publicado,:d,:i) RETURNING id',**dict(body.model_dump(),publicado=int(body.publicado)),d=datetime.now(timezone.utc).isoformat(),i=u['id'])[0]

@router.put('/{nid}')
def update(nid:int,body:News,u=Depends(admin)):
    if not query('UPDATE news SET titulo=:titulo,resumen=:resumen,contenido=:contenido,categoria=:categoria,imagen_url=:imagen_url,publicado=:publicado,autor_id=:i WHERE id=:n RETURNING id',n=nid,i=u['id'],**dict(body.model_dump(),publicado=int(body.publicado))):
        raise HTTPException(404)

@router.delete('/{nid}',dependencies=[Depends(admin)])
def remove(nid:int):
    if not query('DELETE FROM news WHERE id=:n RETURNING id',n=nid):
        raise HTTPException(404)
