"""Worker de tareas programadas (horas de Lima):
  - cada RA_GFS_REFRESH_H horas: fetch_gfs → downscale → compute_risk
  - 06:00: send_alerts (solo si cambió el nivel)

    python -m api.worker            (desde app/)
Ciclo simple sin dependencias. Si el volumen crece, migrar a Celery + Redis (ver docs/DESPLIEGUE.md).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from . import settings as S
from .bot import enviar_alertas
from .db import Base, SessionLocal, engine
from .pipeline import LIMA, ejecutar_corrida

log = logging.getLogger('ranchaalerta.worker')
HORA_ALERTAS = 6


def ciclo():
    Base.metadata.create_all(engine)
    ultima_corrida = datetime.min.replace(tzinfo=LIMA)
    ultimo_envio = None
    while True:
        ahora = datetime.now(LIMA)
        if ahora - ultima_corrida >= timedelta(hours=S.GFS_REFRESH_H):
            db = SessionLocal()
            try:
                c = ejecutar_corrida(db, 'actual')
                log.info('corrida %s: %s', c.id, c.nota)
                ultima_corrida = ahora
            except Exception:
                log.exception('falló la corrida; se reintenta en 15 min')
                ultima_corrida = ahora - timedelta(hours=S.GFS_REFRESH_H) + timedelta(minutes=15)
            finally:
                db.close()
        if ahora.hour == HORA_ALERTAS and ultimo_envio != ahora.date():
            db = SessionLocal()
            try:
                log.info('alertas enviadas: %d', enviar_alertas(db))
                ultimo_envio = ahora.date()
            except Exception:
                log.exception('falló el envío de alertas')
            finally:
                db.close()
        time.sleep(60)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
    ciclo()
