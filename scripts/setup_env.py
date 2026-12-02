"""Crea .env con secretos aleatorios si no existe (no sobrescribe uno existente).

    python scripts/setup_env.py
"""
import secrets
from pathlib import Path

from cryptography.fernet import Fernet

RAIZ = Path(__file__).resolve().parent.parent
ENV = RAIZ / '.env'

if ENV.exists():
    print('.env ya existe; no se modifica.')
else:
    ejemplo = (RAIZ / '.env.example').read_text(encoding='utf-8')
    valores = {
        'RA_JWT_SECRET': secrets.token_urlsafe(48),
        'RA_FERNET_KEY': Fernet.generate_key().decode(),
        'RA_PII_HMAC_KEY': secrets.token_urlsafe(32),
    }
    lineas = []
    for l in ejemplo.splitlines():
        k = l.split('=', 1)[0].strip()
        lineas.append(f'{k}={valores[k]}' if k in valores else l)
    ENV.write_text('\n'.join(lineas) + '\n', encoding='utf-8')
    print('.env creado con secretos aleatorios (no lo subas a git).')
