# Shared DDL for offline SQLite and SQLAlchemy deployments.
DDL = """
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT,actor INTEGER,role TEXT,at_lima TEXT NOT NULL,action TEXT NOT NULL,status INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ml_samples (id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL, camera TEXT NOT NULL, features TEXT NOT NULL, sample_key TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS ml_annotations (eid INTEGER PRIMARY KEY, features TEXT NOT NULL, reviewer INTEGER NOT NULL, updated TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS roles (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL REFERENCES roles(name), version TEXT NOT NULL, manual INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cameras (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL, source TEXT UNIQUE NOT NULL, settings TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS permissions (uid INTEGER REFERENCES users(id) ON DELETE CASCADE, cid INTEGER REFERENCES cameras(id) ON DELETE CASCADE, control INTEGER NOT NULL, PRIMARY KEY(uid,cid));
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, cid INTEGER NOT NULL, camera TEXT NOT NULL, created TEXT NOT NULL, severity TEXT NOT NULL, report TEXT NOT NULL, digest TEXT NOT NULL, image TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forensic_runs (id TEXT PRIMARY KEY,event_id INTEGER NOT NULL REFERENCES events(id),actor INTEGER NOT NULL,created TEXT NOT NULL,state TEXT NOT NULL,model TEXT NOT NULL,payload TEXT,digest TEXT);
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS news (id INTEGER PRIMARY KEY AUTOINCREMENT,titulo TEXT NOT NULL,resumen TEXT NOT NULL,contenido TEXT NOT NULL,categoria TEXT NOT NULL,imagen_url TEXT NOT NULL,publicado INTEGER NOT NULL,fecha_creacion TEXT NOT NULL,autor_id INTEGER REFERENCES users(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS contacts (nombre TEXT PRIMARY KEY,grupo TEXT NOT NULL,telefono TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shifts (uid INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,code TEXT UNIQUE NOT NULL,expires BIGINT NOT NULL,version TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pushes (endpoint TEXT PRIMARY KEY,uid INTEGER REFERENCES users(id) ON DELETE CASCADE,version TEXT NOT NULL,expires BIGINT NOT NULL)
"""
ROLES = ('ADMIN','FUNCIONARIO','OPERADOR','AGENTE')

def map_models(engine):
    from sqlalchemy.orm import DeclarativeBase
    class Base(DeclarativeBase):
        pass
    Base.metadata.reflect(bind=engine, only=['users','roles','permissions','cameras','events','news'])
    global Usuario, Rol, Camara, PermisoCamara, EventoAlerta, Noticia
    class Usuario(Base):
        __table__ = Base.metadata.tables['users']
    class Rol(Base):
        __table__ = Base.metadata.tables['roles']
    class Camara(Base):
        __table__ = Base.metadata.tables['cameras']
    class PermisoCamara(Base):
        __table__ = Base.metadata.tables['permissions']
    class Noticia(Base):
        __table__ = Base.metadata.tables["news"]
    class EventoAlerta(Base):
        __table__ = Base.metadata.tables['events']
