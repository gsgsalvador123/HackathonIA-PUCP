"""Pruebas del producto. Correr desde la raíz:  python -m pytest app/tests -q"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
os.environ.setdefault('RA_DATA_DIR', str(APP / 'data_runtime' / 'test'))

import config_rancha as C  # noqa: E402
from api import risk  # noqa: E402
from api.risk import Hora, blight_units  # noqa: E402


# ---------------------------------------------------------------------------
# Tabla de blight units (Fry et al. 1983): casos frontera
# ---------------------------------------------------------------------------
@pytest.mark.parametrize('horas,t,clase,esperado', [
    (0, 15, 'S', 0), (6, 15, 'S', 0), (7, 15, 'S', 5), (9, 15, 'S', 5), (10, 15, 'S', 6), (13, 15, 'S', 7),
    (24, 15, 'S', 7), (30, 15, 'S', 7),                  # más de 24 h se trata como 24
    (6, 10, 'MS', 0), (7, 10, 'MS', 1), (10, 10, 'MS', 2), (19, 10, 'MS', 5),
    (9, 10, 'MR', 0), (10, 10, 'MR', 1), (16, 10, 'MR', 3),
    (24, 28, 'S', 0), (24, 1, 'S', 0),                  # demasiado calor o frío: 0
    (7, 25, 'S', 1), (19, 25, 'S', 5), (16, 25, 'MR', 1), (13, 5, 'S', 2), (13, 5, 'MS', 1),
])
def test_blight_units(horas, t, clase, esperado):
    assert blight_units(horas, t, clase) == esperado


def test_bandas_borde():
    assert risk.banda_temperatura(22.4) == '13-22'
    assert risk.banda_temperatura(22.6) == '23-27'
    assert risk.banda_temperatura(12.4) == '8-12'
    assert risk.banda_temperatura(2.4) == '<3'


def _serie(n, rh=95.0, tc=15.0, viento=2.0, lluvia=0.0, inicio=datetime(2026, 2, 1, 12)):
    return [Hora(t=inicio + timedelta(hours=k), rh=rh, tc=tc, viento=viento, lluvia=lluvia) for k in range(n)]


def test_rancha_periodo_mediodia():
    # 10 h húmedas que empiezan a las 12:00 → un periodo, 6 BU (13-22 °C, S)
    h = _serie(10) + _serie(14, rh=50, inicio=datetime(2026, 2, 1, 22))
    dias = risk.rancha_por_dia(h, 'S')
    assert len(dias) == 1 and dias[0].bu == 6 and dias[0].racha_max_h == 10


def test_lluvia_cuenta_como_humeda():
    h = _serie(8, rh=60, lluvia=1.0)
    assert risk.rancha_por_dia(h, 'S')[0].bu == 5


def test_nivel_aplicar_y_regla_5_dias():
    h = _serie(24 * 6)                                     # 6 días saturados: 7 BU por día
    hoy = datetime(2026, 2, 7, 12)
    assert risk.evaluar_parcela(h, 'S', hoy, None)['rancha']['nivel'] == 'APLICAR'
    # aplicó hace 3 días: aunque supere el umbral, no se recomienda volver a aplicar
    r = risk.evaluar_parcela(h, 'S', hoy, hoy - timedelta(days=3))
    assert r['rancha']['nivel'] != 'APLICAR'


# ---------------------------------------------------------------------------
# Ventana de aplicación
# ---------------------------------------------------------------------------
def test_ventana_apta_de_dia():
    h = _serie(72, rh=70, tc=15, viento=2.2, inicio=datetime(2026, 2, 1, 0))
    v = risk.ventana_aplicacion(h, datetime(2026, 2, 1, 0))
    assert v and all(C.HORA_LIMA_INICIO <= datetime.fromisoformat(b['inicio']).hour < C.HORA_LIMA_FIN for b in v)


def test_ventana_descarta_viento_y_lluvia():
    fuerte = _serie(72, rh=70, viento=5.0, inicio=datetime(2026, 2, 1, 0))
    assert risk.ventana_aplicacion(fuerte, datetime(2026, 2, 1, 0)) == []
    lluvia = _serie(72, rh=70, viento=2.2, lluvia=1.0, inicio=datetime(2026, 2, 1, 0))
    assert risk.ventana_aplicacion(lluvia, datetime(2026, 2, 1, 0)) == []


def test_helada():
    h = _serie(24, tc=-1.5, inicio=datetime(2026, 7, 1, 0))
    assert risk.helada(h, datetime(2026, 7, 1, 0))['nivel'] == 'ALERTA'
    h = _serie(24, tc=1.5, inicio=datetime(2026, 7, 1, 0))
    assert risk.helada(h, datetime(2026, 7, 1, 0))['nivel'] == 'VIGILANCIA'


# ---------------------------------------------------------------------------
# Píxel desde lat/lon: fila 0 = SUR
# ---------------------------------------------------------------------------
def test_pixel_orientacion():
    from api.pipeline import pixel_de, static
    st = static()
    i_sur, _ = pixel_de(float(st['wrf_lats'].min()), -77.5)
    i_norte, _ = pixel_de(float(st['wrf_lats'].max()), -77.5)
    assert i_sur == 0 and i_norte == 69
    _, j_oeste = pixel_de(-9.3, float(st['wrf_lons'].min()))
    assert j_oeste == 0
    # Huaraz (~3050 m): el DEM del píxel debe ser de valle andino, no de costa
    i, j = pixel_de(-9.528, -77.528)
    assert 2500 < st['dem'][i, j] < 3600


def test_suavizado_reinicio_wrf():
    from api.pipeline import suavizar_reinicio_wrf
    t = np.array(['2026020122', '2026020123', '2026020200', '2026020201'])
    Y = np.zeros((4, 1, 1, 4), np.float32); Y[:, 0, 0, 1] = [10, 9, 6, 9]
    assert suavizar_reinicio_wrf(Y, t)[2, 0, 0, 1] == pytest.approx(9.0)


# ---------------------------------------------------------------------------
# Seguridad
# ---------------------------------------------------------------------------
def test_password_y_pii():
    from api.security import hash_password, verify_password, hash_telefono, normalizar_telefono
    h = hash_password('clave-segura-123')
    assert verify_password('clave-segura-123', h) and not verify_password('otra', h)
    assert normalizar_telefono('987 654 321') == '+51987654321'
    assert hash_telefono('987654321') == hash_telefono('+51 987 654 321')


def test_firma_twilio(monkeypatch):
    from api import security, settings
    monkeypatch.setattr(settings, 'TWILIO_AUTH_TOKEN', 'token-de-prueba')
    import base64, hashlib, hmac
    url, params = 'https://ejemplo.pe/api/webhook/whatsapp', {'Body': 'hola', 'From': 'whatsapp:+51900000001'}
    s = url + ''.join(k + params[k] for k in sorted(params))
    firma = base64.b64encode(hmac.new(b'token-de-prueba', s.encode(), hashlib.sha1).digest()).decode()
    assert security.firma_twilio_valida(url, params, firma)
    assert not security.firma_twilio_valida(url, params, 'falsa')


# ---------------------------------------------------------------------------
# API: webhook simulado, CSRF, comparador (usa la BD de desarrollo sembrada)
# ---------------------------------------------------------------------------
@pytest.fixture(scope='module')
def cliente():
    from fastapi.testclient import TestClient
    from api.db import SessionLocal
    from api.models import Corrida
    from api.main import app
    db = SessionLocal()
    if not db.query(Corrida).first():                  # BD de pruebas aislada: se siembra una vez
        import subprocess
        subprocess.run([sys.executable, str(APP.parent / 'scripts' / 'seed.py')], check=True,
                       env={**os.environ}, capture_output=True)
    db.close()
    from api.db import engine
    engine.dispose()                                   # descarta conexiones abiertas antes de recrear la BD
    return TestClient(app)


def _login(c):
    if c.get('/api/auth/me').status_code == 200:      # la sesión ya está abierta (evita el límite de intentos)
        return
    from api.settings import DATA_DIR                  # credenciales de la BD que usa la API (la de pruebas)
    cred = (DATA_DIR / 'CREDENCIALES_DEMO.txt').read_text(encoding='utf-8').split('\n')[1:]
    adm = [l.split() for l in cred if l.startswith('admin')][0]
    r = c.post('/api/auth/login', json={'email': adm[1], 'password': adm[2]}, headers={'X-RA-CSRF': '1'})
    assert r.status_code == 200, r.text


def test_csrf_y_auth(cliente):
    assert cliente.post('/api/auth/login', json={'email': 'x@y.z', 'password': 'x'}).status_code == 403
    assert cliente.get('/api/kpis').status_code in (401, 200)


def _wa(cliente, tel, texto='', **kw):
    data = {'From': f'whatsapp:{tel}', 'Body': texto}
    if 'lat' in kw:
        data.update(Latitude=str(kw['lat']), Longitude=str(kw['lon']))
    r = cliente.post('/api/webhook/whatsapp', data=data)
    assert r.status_code == 200


def test_webhook_registro_completo(cliente):
    # Orden del documento de diseño: idioma → nombre → ubicación → confirmación → permiso
    tel = '+51 900 123 4' + str(np.random.randint(10, 99))
    for texto in ['Hola', '1', 'María Pérez']:
        _wa(cliente, tel, texto)
    _wa(cliente, tel, lat=-9.28, lon=-77.64)
    _wa(cliente, tel, 'Sí, es correcto')
    _wa(cliente, tel, 'Acepto')
    _login(cliente)
    conv = cliente.get('/api/simulador/conversacion', params={'telefono': tel}).json()
    salida = [m for m in conv if m['dir'] == 'out']
    claves = [m['clave'] for m in salida]
    assert claves == ['reg_bienvenida', 'reg_nombre', 'reg_ubicacion', 'reg_confirma_chacra', 'reg_permiso',
                      'reg_listo']
    assert salida[0]['extra']['botones'] == ['Español', 'Runasimi']
    assert 'Listo, María' in salida[-1]['texto'] and 'Rancha' in salida[-1]['texto']
    assert salida[-1]['extra']['pie'].startswith('Índice agronómico')
    img = salida[-1]['extra'].get('imagen')
    assert img and cliente.get(img).headers['content-type'] == 'image/png'
    assert cliente.get('/api/media/..%2F..%2Fsecreto.png').status_code == 404


def test_bot_menu_y_derivacion(cliente):
    tel = '+51 900 222 3' + str(np.random.randint(10, 99))
    for texto in ['Hola', '1', 'Pedro', 'Carhuaz', 'SI', 'ACEPTO']:
        _wa(cliente, tel, texto)
    for texto in ['2', '¿Qué producto le echo?', 'PAUSAR', 'HOY', 'ACTIVAR', 'asdf', 'qwerty']:
        _wa(cliente, tel, texto)
    _login(cliente)
    conv = cliente.get('/api/simulador/conversacion', params={'telefono': tel}).json()
    claves = [m['clave'] for m in conv if m['dir'] == 'out'][6:]
    assert claves == ['pronostico', 'productos', 'pausar', 'pausar', 'activar', 'no_entiende_1', 'derivar_tecnico']
    deriv = [m for m in conv if m['clave'] == 'derivar_tecnico'][0]
    assert 'Rosa' in deriv['texto'] and deriv['extra']['llamar']
    # Avisos que el sistema envía solo: rancha, helada y vecinal, con imagen y pie
    for tipo in ['rancha', 'helada', 'vecinal']:
        r = cliente.post('/api/simulador/escenario', json={'telefono': tel, 'tipo': tipo}, headers={'X-RA-CSRF': '1'})
        assert r.status_code == 200, r.text
    conv = cliente.get('/api/simulador/conversacion', params={'telefono': tel}).json()
    ult = [m for m in conv if m['dir'] == 'out'][-3:]
    assert [m['clave'] for m in ult][1:] == ['alerta_helada', 'alerta_vecinal']
    assert all(m['extra'].get('imagen') for m in ult)


def test_bot_fuera_de_servicio(cliente):
    tel = '+51 900 333 4' + str(np.random.randint(10, 99))
    for texto in ['Hola', '1', 'Ana', 'Marcará', 'SI', 'ACEPTO']:
        _wa(cliente, tel, texto)
    _login(cliente)
    h = {'X-RA-CSRF': '1'}
    assert cliente.post('/api/simulador/escenario', json={'telefono': tel, 'tipo': 'fuera_servicio'},
                        headers=h).status_code == 200
    assert cliente.post('/api/simulador/escenario', json={'telefono': tel, 'tipo': 'de_vuelta'},
                        headers=h).status_code == 200
    conv = cliente.get('/api/simulador/conversacion', params={'telefono': tel}).json()
    claves = [m['clave'] for m in conv if m['dir'] == 'out']
    assert claves[-2:] == ['fuera_servicio', 'de_vuelta']


def test_silencio_nocturno():
    from api.bot import en_silencio
    from api.pipeline import LIMA
    assert en_silencio(datetime(2026, 12, 7, 22, 0, tzinfo=LIMA))
    assert en_silencio(datetime(2026, 12, 7, 5, 59, tzinfo=LIMA))
    assert not en_silencio(datetime(2026, 12, 7, 6, 0, tzinfo=LIMA))
    assert not en_silencio(datetime(2026, 12, 7, 16, 30, tzinfo=LIMA))


def test_comparador(cliente):
    _login(cliente)
    pares = cliente.get('/api/comparador').json()['pares']
    assert len(pares) == 2
    a, b = pares
    assert a['parcela']['altitud'] <= b['parcela']['altitud']
    assert {'modelo', 'base'} <= set(a)


def test_escena_3d(cliente):
    # La portada es pública: solo relieve y campos del modelo, sin datos de productores
    e = cliente.get('/api/publico/escena').json()
    assert e['filas'] * e['cols'] == len(e['dem']) == len(e['t']) == len(e['u']) == 2450
    assert not {'parcelas', 'agricultores', 'telefono'} & set(e)
    assert 100 < min(e['dem']) and max(e['dem']) < 6500
    _login(cliente)
    e2 = cliente.get(f"/api/corridas/{e['corrida']}/escena", params={'hora': 0}).json()
    assert e2['hora'] == 0 and len(e2['riesgo']) == 2450


# ---------------------------------------------------------------------------
# WhatsApp Cloud API (Meta)
# ---------------------------------------------------------------------------
def test_meta_firma_y_mensajes(monkeypatch):
    import hashlib, hmac, json
    from api import settings, whatsapp_meta as W
    monkeypatch.setattr(settings, 'META_APP_SECRET', 'secreto-de-prueba')
    payload = {'entry': [{'changes': [{'value': {'messages': [
        {'id': 'wamid.1', 'from': '51987654321', 'type': 'text', 'text': {'body': 'Hola'}},
        {'id': 'wamid.2', 'from': '51987654321', 'type': 'location', 'location': {'latitude': -9.28, 'longitude': -77.64}},
        {'id': 'wamid.3', 'from': '51987654321', 'type': 'image', 'image': {'id': 'MEDIA1'}},
        {'id': 'wamid.4', 'from': '51987654321', 'type': 'sticker', 'sticker': {}},
    ], 'statuses': [{'id': 'x', 'status': 'read'}]}}]}]}
    cuerpo = json.dumps(payload).encode()
    firma = 'sha256=' + hmac.new(b'secreto-de-prueba', cuerpo, hashlib.sha256).hexdigest()
    assert W.firma_valida(cuerpo, firma) and not W.firma_valida(cuerpo, 'sha256=00') and not W.firma_valida(cuerpo, None)
    ms = W.leer_mensajes(payload)
    assert [m['tipo'] for m in ms] == ['text', 'location', 'image']
    assert ms[0]['telefono'] == '+51987654321' and ms[1]['lat'] == -9.28 and ms[2]['media_id'] == 'MEDIA1'
    assert W.limpiar_parametro('a\nb\t c      d') == 'a · b ·  c   d'


def test_meta_verificacion_webhook(cliente, monkeypatch):
    from api import settings
    monkeypatch.setattr(settings, 'META_WA_VERIFY_TOKEN', 'mi-token')
    ok = cliente.get('/api/webhook/meta', params={'hub.mode': 'subscribe', 'hub.verify_token': 'mi-token', 'hub.challenge': '12345'})
    assert ok.status_code == 200 and ok.text == '12345'
    assert cliente.get('/api/webhook/meta', params={'hub.mode': 'subscribe', 'hub.verify_token': 'otro', 'hub.challenge': '1'}).status_code == 403
    assert cliente.post('/api/webhook/meta', content=b'{}', headers={'X-Hub-Signature-256': 'sha256=00'}).status_code == 403
