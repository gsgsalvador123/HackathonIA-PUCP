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
