"""Conexión a la base de datos (SQLAlchemy 2)."""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .settings import DATABASE_URL

_sqlite = DATABASE_URL.startswith('sqlite')
engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True,
                       connect_args={'check_same_thread': False} if _sqlite else {})

if _sqlite:
    @event.listens_for(engine, 'connect')
    def _pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute('PRAGMA journal_mode=WAL')
        cur.execute('PRAGMA foreign_keys=ON')
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def migrar(engine_=None):
    """Columnas nuevas en bases ya creadas (create_all no altera tablas existentes)."""
    from sqlalchemy import inspect, text
    e = engine_ or engine
    cols = {c['name'] for c in inspect(e).get_columns('mensaje')} if inspect(e).has_table('mensaje') else None
    if cols is not None and 'extra' not in cols:
        with e.begin() as con:
            con.execute(text('ALTER TABLE mensaje ADD COLUMN extra JSON'))


def sincronizar_plantillas():
    """Agrega las plantillas nuevas y reemplaza las que usan variables distintas a las actuales
    (las editadas en el panel que conservan sus variables se respetan)."""
    import string
    from .catalogos import PLANTILLAS_ES
    from .models import Plantilla
    campos = lambda t: {f for _, f, _, _ in string.Formatter().parse(t) if f}  # noqa: E731
    db = SessionLocal()
    try:
        actuales = {p.clave: p for p in db.query(Plantilla).filter_by(idioma='es')}
        for clave, texto in PLANTILLAS_ES.items():
            p = actuales.get(clave)
            if p is None:
                db.add(Plantilla(clave=clave, idioma='es', texto=texto, validado=True))
            elif campos(p.texto) != campos(texto):
                p.texto = texto
        db.commit()
    finally:
        db.close()
