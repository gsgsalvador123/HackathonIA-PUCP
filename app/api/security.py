"""Seguridad: contraseñas (scrypt), JWT, cifrado de datos personales (Fernet), HMAC para búsquedas,
rate limiting por IP, cabeceras HTTP seguras, límite de tamaño y firma de Twilio."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet
from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from . import settings as S

# ---------------------------------------------------------------------------
# Contraseñas: scrypt (memoria-dura, resistente a GPU), sal aleatoria de 16 bytes
# ---------------------------------------------------------------------------
_N, _R, _P = 2 ** 14, 8, 1


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(pw.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f'scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}'


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split('$')
        calc = hashlib.scrypt(pw.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                              dklen=len(base64.b64decode(dk)))
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except Exception:
        return False


def password_valida(pw: str) -> bool:
    return len(pw) >= 10 and any(c.isdigit() for c in pw) and any(c.isalpha() for c in pw)


# ---------------------------------------------------------------------------
# JWT (cookie httpOnly; el token nunca toca el JavaScript del navegador)
# ---------------------------------------------------------------------------
COOKIE = 'ra_session'


def crear_token(user_id: int, rol: str, inst: int | None) -> str:
    now = datetime.now(timezone.utc)
    payload = {'sub': str(user_id), 'rol': rol, 'inst': inst, 'iat': now,
               'exp': now + timedelta(minutes=S.JWT_TTL_MIN), 'jti': secrets.token_hex(8)}
    return jwt.encode(payload, S.JWT_SECRET, algorithm='HS256')


def leer_token(token: str) -> dict:
    try:
        return jwt.decode(token, S.JWT_SECRET, algorithms=['HS256'], options={'require': ['exp', 'sub']})
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail='Sesión inválida o vencida')


# ---------------------------------------------------------------------------
# Datos personales: teléfono cifrado (Fernet) + HMAC-SHA256 para buscar sin descifrar
# ---------------------------------------------------------------------------
def _fernet() -> Fernet:
    if not S.FERNET_KEY:
        raise RuntimeError('Falta RA_FERNET_KEY en .env (corre: python scripts/setup_env.py)')
    return Fernet(S.FERNET_KEY.encode())


def normalizar_telefono(tel: str) -> str:
    dig = ''.join(c for c in tel if c.isdigit())
    if len(dig) == 9 and dig.startswith('9'):
        dig = '51' + dig                         # celular peruano sin código de país
    return '+' + dig


def cifrar(texto: str) -> str:
    return _fernet().encrypt(texto.encode()).decode()


def descifrar(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def hash_telefono(tel: str) -> str:
    return hmac.new(S.PII_HMAC_KEY.encode(), normalizar_telefono(tel).encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# Rate limiting (ventana deslizante en memoria, por IP y grupo). En producción: Redis + Caddy + CDN.
# ---------------------------------------------------------------------------
class RateLimiter:
    def __init__(self):
        self.hits: dict[tuple[str, str], deque] = defaultdict(deque)

    def permitir(self, ip: str, grupo: str) -> tuple[bool, int]:
        lim, ventana = S.RATE_LIMITS[grupo]
        now = time.monotonic()
        q = self.hits[(ip, grupo)]
        while q and now - q[0] > ventana:
            q.popleft()
        if len(q) >= lim:
            return False, int(ventana - (now - q[0])) + 1
        q.append(now)
        if len(self.hits) > 50_000:              # evita crecer sin límite ante IPs falsas
            self.hits.clear()
        return True, 0


limiter = RateLimiter()


def ip_cliente(req: Request) -> str:
    # Detrás de Caddy se usa X-Forwarded-For (Caddy lo reescribe; no se confía en el valor del cliente)
    if not S.DEBUG:
        xff = req.headers.get('x-forwarded-for')
        if xff:
            return xff.split(',')[0].strip()
    return req.client.host if req.client else 'desconocida'


def grupo_ruta(path: str) -> str:
    if path.startswith('/api/auth/login'):
        return 'login'
    if path.startswith('/api/webhook'):
        return 'webhook'
    return 'api'


CSP = ("default-src 'none'; frame-ancestors 'none'; base-uri 'none'")


class SecurityMiddleware(BaseHTTPMiddleware):
    """Rate limit + límite de cuerpo + cabeceras de seguridad + protección CSRF básica."""

    async def dispatch(self, request: Request, call_next):
        ip = ip_cliente(request)
        ok, retry = limiter.permitir(ip, grupo_ruta(request.url.path))
        if not ok:
            return JSONResponse({'detail': 'Demasiadas solicitudes. Intenta en unos segundos.'},
                                status_code=429, headers={'Retry-After': str(retry)})
        cl = request.headers.get('content-length')
        if cl and cl.isdigit() and int(cl) > S.MAX_BODY_BYTES:
            return JSONResponse({'detail': 'Cuerpo demasiado grande'}, status_code=413)
        # CSRF: las peticiones que cambian estado desde el panel deben traer la cabecera X-RA-CSRF
        # (un formulario de otro sitio no puede enviarla). El webhook usa firma propia.
        if (request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and request.url.path.startswith('/api/')
                and not request.url.path.startswith('/api/webhook')
                and request.headers.get('x-ra-csrf') != '1'):
            return JSONResponse({'detail': 'Falta cabecera anti-CSRF'}, status_code=403)
        resp = await call_next(request)
        h = resp.headers
        h['X-Content-Type-Options'] = 'nosniff'
        h['X-Frame-Options'] = 'DENY'
        h['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        h['Permissions-Policy'] = 'geolocation=(), camera=(), microphone=()'
        h['Cross-Origin-Opener-Policy'] = 'same-origin'
        if 'content-security-policy' not in h and resp.headers.get('content-type', '').startswith('application/json'):
            h['Content-Security-Policy'] = CSP
        if not S.DEBUG:
            h['Strict-Transport-Security'] = 'max-age=63072000; includeSubDomains; preload'
        h['Cache-Control'] = h.get('Cache-Control', 'no-store')
        return resp


# ---------------------------------------------------------------------------
# Firma de Twilio (X-Twilio-Signature): HMAC-SHA1 de URL + parámetros ordenados
# ---------------------------------------------------------------------------
def firma_twilio_valida(url: str, params: dict, firma: str) -> bool:
    if not S.TWILIO_AUTH_TOKEN:
        return False
    s = url + ''.join(k + params[k] for k in sorted(params))
    calc = base64.b64encode(hmac.new(S.TWILIO_AUTH_TOKEN.encode(), s.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(calc, firma or '')
