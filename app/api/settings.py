"""Configuración por variables de entorno (.env). Los secretos nunca van en el código."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

APP = Path(__file__).resolve().parent.parent          # carpeta app/
RAIZ = APP.parent


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv(RAIZ / '.env')


def _get(name: str, default: str | None = None, required_in_prod: bool = False) -> str:
    v = os.environ.get(name, default)
    if v is None or v == '':
        if required_in_prod and ENV == 'production':
            raise RuntimeError(f'Falta la variable de entorno {name}')
        return ''
    return v


ENV = os.environ.get('RA_ENV', 'development')
DEBUG = ENV != 'production'

# Base de datos: SQLite en local; PostgreSQL + PostGIS en producción (DATABASE_URL)
DATA_DIR = Path(_get('RA_DATA_DIR', str(RAIZ / 'app' / 'data_runtime')))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = _get('DATABASE_URL', f"sqlite:///{(DATA_DIR / 'ranchaalerta.db').as_posix()}")
RUNS_DIR = DATA_DIR / 'runs'
RUNS_DIR.mkdir(exist_ok=True)
PHOTOS_DIR = DATA_DIR / 'photos'
PHOTOS_DIR.mkdir(exist_ok=True)
STATIC_NPZ = Path(_get('RA_STATIC_NPZ', str(RAIZ / 'data' / 'static.npz')))

# Secretos (en desarrollo se generan efímeros si faltan; en producción son obligatorios)
JWT_SECRET = _get('RA_JWT_SECRET', required_in_prod=True) or secrets.token_urlsafe(48)
JWT_TTL_MIN = int(_get('RA_JWT_TTL_MIN', '60'))
FERNET_KEY = _get('RA_FERNET_KEY', required_in_prod=True)
PII_HMAC_KEY = _get('RA_PII_HMAC_KEY', required_in_prod=True) or 'dev-only-hmac-key'

# Mensajería
MESSAGING_PROVIDER = _get('RA_MESSAGING_PROVIDER', 'simulado')      # simulado | meta | twilio
# WhatsApp Cloud API (Meta)
META_WA_TOKEN = _get('META_WA_TOKEN')                     # token de acceso (usuario del sistema, permanente)
META_WA_PHONE_NUMBER_ID = _get('META_WA_PHONE_NUMBER_ID')
META_WA_VERIFY_TOKEN = _get('META_WA_VERIFY_TOKEN')       # el que pones al configurar el webhook en Meta
META_APP_SECRET = _get('META_APP_SECRET')                 # para verificar X-Hub-Signature-256
META_API_VERSION = _get('META_API_VERSION', 'v21.0')
META_TEMPLATE_LANG = _get('META_TEMPLATE_LANG', 'es')
# Plantillas aprobadas en Meta para mensajes fuera de la ventana de 24 h (ver docs/WHATSAPP_META.md)
META_TEMPLATE_ALERTA = _get('META_TEMPLATE_ALERTA', 'alerta_rancha')
META_TEMPLATE_VECINAL = _get('META_TEMPLATE_VECINAL', 'alerta_vecinal')
TWILIO_AUTH_TOKEN = _get('TWILIO_AUTH_TOKEN')
TWILIO_ACCOUNT_SID = _get('TWILIO_ACCOUNT_SID')
TWILIO_WHATSAPP_FROM = _get('TWILIO_WHATSAPP_FROM')
PUBLIC_BASE_URL = _get('RA_PUBLIC_BASE_URL', 'http://localhost:8000')

# Seguridad HTTP
ALLOWED_ORIGINS = [o for o in _get('RA_ALLOWED_ORIGINS', 'http://localhost:3000').split(',') if o]
COOKIE_SECURE = ENV == 'production'
MAX_BODY_BYTES = int(_get('RA_MAX_BODY_BYTES', str(6 * 1024 * 1024)))
RATE_LIMITS = {                      # (peticiones, ventana en segundos) por IP y grupo
    'login': (5, 60),
    'webhook': (60, 60),
    'api': (240, 60),
}
LOGIN_MAX_FALLOS = 5
LOGIN_BLOQUEO_MIN = 15

# GFS / pipeline
GFS_CACHE = DATA_DIR / 'gfs_cache.npz'
GFS_REFRESH_H = float(_get('RA_GFS_REFRESH_H', '6'))
FORECAST_HOURS = int(_get('RA_FORECAST_HOURS', '120'))
PAST_HOURS = int(_get('RA_PAST_HOURS', '168'))     # 7 días de historia para acumular unidades de riesgo
