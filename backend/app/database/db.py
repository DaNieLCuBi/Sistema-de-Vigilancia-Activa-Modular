import os, sqlite3, threading
from contextlib import contextmanager
from ..core.config import BASE
from . import models

url = os.getenv('DATABASE_URL', 'sqlite:///' + (BASE/'node.db').as_posix())
pg = url.startswith('postgresql')
lock = threading.RLock()
try:
    from sqlalchemy import create_engine, event, text
    from sqlalchemy.orm import Session
except ImportError:
    if pg or os.getenv('PRODUCTION'):
        raise
    engine = None
else:
    engine = create_engine(url.replace('postgresql://','postgresql+psycopg://'), pool_pre_ping=True)
    if not pg:
        @event.listens_for(engine, 'connect')
        def foreign_keys(conn, record):
            conn.execute('PRAGMA foreign_keys=ON')

@contextmanager
def transaction():
    with lock:
        if engine is not None:
            with Session(engine) as session, session.begin():
                def execute(sql, **params):
                    r = session.execute(text(sql), params)
                    return [dict(x) for x in r.mappings()] if r.returns_rows else []
                yield execute
        else:
            db = sqlite3.connect(url.removeprefix('sqlite:///'))
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            try:
                with db:
                    yield lambda sql, **params: [dict(x) for x in db.execute(sql, params)]
            finally:
                db.close()

def query(sql, **params):
    with transaction() as run:
        return run(sql, **params)

def init():
    from ..core.security import hash_password, nonce
    with transaction() as run:
        for statement in models.DDL.split(';'):
            run(statement.replace('INTEGER PRIMARY KEY AUTOINCREMENT','SERIAL PRIMARY KEY') if pg else statement)
        cols={r['column_name'] for r in run("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='events'")} if pg else {r['name'] for r in run('PRAGMA table_info(events)')}
        for key,kind in dict(ubicacion='TEXT',ml_features='TEXT',auto_nivel='TEXT',auto_tipo='TEXT',auto_fuente='TEXT',nivel_riesgo='TEXT',tipo_objeto='TEXT',revisor='INTEGER',revision_fecha='TEXT',lat='DOUBLE PRECISION',lon='DOUBLE PRECISION',estado="TEXT DEFAULT 'PENDIENTE'",agente_id='INTEGER',cierre='TEXT',foto_cierre='TEXT',hash_cierre='TEXT',categoria='TEXT',descripcion='TEXT').items():
            if key not in cols:
                run(f'ALTER TABLE events ADD COLUMN {key} {kind}')
        run('CREATE INDEX IF NOT EXISTS ix_events_created ON events(created)')
        for role in models.ROLES:
            run('INSERT INTO roles VALUES (:role) ON CONFLICT DO NOTHING', role=role)
        run("INSERT INTO settings VALUES ('level',2) ON CONFLICT DO NOTHING")
        if not run('SELECT id FROM users LIMIT 1'):
            pwd = os.environ.get('ADMIN_PASSWORD','')
            if not 12 <= len(pwd.encode()) <= 72:
                raise RuntimeError('Define ADMIN_PASSWORD de 12 a 72 bytes')
            run("INSERT INTO users(name,password,role,version,manual) VALUES ('admin',:pwd,'ADMIN',:v,1)",pwd=hash_password(pwd),v=nonce())
        from .seed import seed
        seed(run)
    from ..services.triage import classify_pending
    classify_pending()
    if engine is not None:
        models.map_models(engine)
