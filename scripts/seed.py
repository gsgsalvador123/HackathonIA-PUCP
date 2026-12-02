"""Semilla de la demo: institución, usuarios del panel, caseríos, plantillas, agricultores y parcelas
ficticios, y una corrida con el episodio guardado (funciona sin internet).

    python scripts/seed.py            # crea todo (borra la BD local de desarrollo)
"""
import secrets
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'app'))

from api import settings as S  # noqa: E402

if S.ENV == 'production':
    raise SystemExit('No se corre la semilla en producción.')

from datetime import datetime, timezone  # noqa: E402

import config_rancha as C  # noqa: E402
from api.catalogos import CASERIOS, DEMO_AGRICULTORES, PLANTILLAS_ES  # noqa: E402
from api.db import Base, SessionLocal, engine  # noqa: E402
from api.models import Agricultor, Caserio, Institucion, Parcela, Plantilla, UsuarioPanel  # noqa: E402
from api.pipeline import ejecutar_corrida, pixel_de, static  # noqa: E402
from api.security import cifrar, hash_password, hash_telefono, normalizar_telefono  # noqa: E402

Base.metadata.drop_all(engine)
Base.metadata.create_all(engine)
db = SessionLocal()
st = static()

inst = Institucion(nombre='Asociación de Productores de Papa del Callejón de Huaylas (demo)', tipo='asociacion')
db.add(inst); db.flush()

cred = []
for email, nombre, rol, ins in [('superadmin@ranchaalerta.local', 'Superadmin', 'superadmin', None),
                                ('admin@asociacion.local', 'Coordinadora de la asociación', 'admin', inst.id),
                                ('tecnico@asociacion.local', 'Técnico de campo', 'tecnico', inst.id)]:
    pw = secrets.token_urlsafe(9) + '7a'
    db.add(UsuarioPanel(email=email, nombre=nombre, rol=rol, password_hash=hash_password(pw), institucion_id=ins))
    cred.append(f'{rol:11s} {email:32s} {pw}')

cas = {}
for nombre, dist, prov, lat, lon in CASERIOS:
    i, j = pixel_de(lat, lon)
    c = Caserio(nombre=nombre, distrito=dist, provincia=prov, lat=lat, lon=lon, altitud=float(st['dem'][i, j]),
                verificado=False)
    db.add(c); cas[nombre] = c
db.flush()

for clave, texto in PLANTILLAS_ES.items():
    db.add(Plantilla(clave=clave, idioma='es', texto=texto, validado=True))

for nombre, tel, idioma, caserio, dlat, dlon, var in DEMO_AGRICULTORES:
    t = normalizar_telefono(tel)
    ag = Agricultor(telefono_cifrado=cifrar(t), telefono_hash=hash_telefono(t), telefono_ultimos4=t[-4:],
                    nombre=nombre + ' (ficticio)', idioma=idioma, consentimiento=datetime.now(timezone.utc),
                    institucion_id=inst.id, estado_bot='activo')
    db.add(ag); db.flush()
    c = cas[caserio]
    lat, lon = c.lat + dlat, c.lon + dlon
    i, j = pixel_de(lat, lon)
    db.add(Parcela(agricultor_id=ag.id, nombre=f'Chacra en {caserio}', lat=lat, lon=lon, caserio_id=c.id,
                   pixel_i=i, pixel_j=j, altitud=float(st['dem'][i, j]), variedad=var, clase=C.VARIEDADES[var]))
db.commit()

c = ejecutar_corrida(db, 'demo')
print(f'Corrida demo #{c.id}: {c.nota}')
out = S.DATA_DIR / 'CREDENCIALES_DEMO.txt'
out.write_text('Usuarios del panel (demo local; cámbialos antes de cualquier despliegue)\n' + '\n'.join(cred) + '\n',
               encoding='utf-8')
print('\n'.join(cred))
print('Credenciales guardadas en', out)
