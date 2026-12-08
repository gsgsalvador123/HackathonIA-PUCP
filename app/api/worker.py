"""Worker de tareas programadas (horas de Lima):
  - cada RA_GFS_REFRESH_H horas: fetch_gfs → downscale → compute_risk
  - 06:00: avisos que quedaron en cola de noche y avisos de rancha (solo si cambió el nivel)
  - 16:30: aviso de helada para esta noche
  - cada hora: fotos sin revisar por más de 24 h
  - de 21:00 a 06:00 no se envían avisos que nadie pidió (quedan en cola)

    python -m api.worker            (desde app/)
Ciclo simple sin dependencias. Si el volumen crece, migrar a Celery + Redis (ver docs/DESPLIEGUE.md).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from . import settings as S
from .bot import avisar_de_vuelta, avisar_fotos_sin_respuesta, enviar_alertas, enviar_cola, enviar_heladas
from .db import Base, SessionLocal, engine, migrar
from .pipeline import LIMA, ejecutar_corrida

log = logging.getLogger('ranchaalerta.worker')
HORA_ALERTAS = 6
HORA_HELADA = (16, 30)


def ciclo():
    Base.metadata.create_all(engine)
    migrar()
    ultima_corrida = datetime.min.replace(tzinfo=LIMA)
    ultimo_envio = ultimo_helada = ultima_revision = None
    while True:
        ahora = datetime.now(LIMA)
        if ahora - ultima_corrida >= timedelta(hours=S.GFS_REFRESH_H):
            db = SessionLocal()
            try:
                c = ejecutar_corrida(db, 'actual')
                log.info('corrida %s: %s', c.id, c.nota)
                ultima_corrida = ahora
                if c.estado == 'ok':
                    avisar_de_vuelta(db)
            except Exception:
                log.exception('falló la corrida; se reintenta en 15 min')
                ultima_corrida = ahora - timedelta(hours=S.GFS_REFRESH_H) + timedelta(minutes=15)
            finally:
                db.close()
        if ahora.hour == HORA_ALERTAS and ultimo_envio != ahora.date():
            db = SessionLocal()
            try:
                log.info('en cola enviados: %d · alertas enviadas: %d', enviar_cola(db), enviar_alertas(db))
                ultimo_envio = ahora.date()
            except Exception:
                log.exception('falló el envío de alertas')
            finally:
                db.close()
        if (ahora.hour, ahora.minute) >= HORA_HELADA and ahora.hour < 21 and ultimo_helada != ahora.date():
            db = SessionLocal()
            try:
                log.info('avisos de helada: %d', enviar_heladas(db))
                ultimo_helada = ahora.date()
            except Exception:
                log.exception('falló el aviso de helada')
            finally:
                db.close()
        if ultima_revision != (ahora.date(), ahora.hour) and not (ahora.hour >= 21 or ahora.hour < 6):
            db = SessionLocal()
            try:
                avisar_fotos_sin_respuesta(db)
                ultima_revision = (ahora.date(), ahora.hour)
            except Exception:
                log.exception('falló la revisión de fotos')
            finally:
                db.close()
        time.sleep(60)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
    ciclo()
