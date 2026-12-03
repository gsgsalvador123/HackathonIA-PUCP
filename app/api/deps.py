"""Dependencias compartidas de la API: usuario actual, roles, auditoría y consultas con alcance por institución."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from .bot import ultima_corrida
from .models import Agricultor, Auditoria, Corrida, Parcela, RiesgoParcelaDia
from .security import COOKIE, ip_cliente, leer_token


class Usuario(BaseModel):
    id: int
    rol: str
    inst: int | None


def usuario_actual(request: Request) -> Usuario:
    tok = request.cookies.get(COOKIE)
    if not tok:
        raise HTTPException(401, 'No autenticado')
    p = leer_token(tok)
    return Usuario(id=int(p['sub']), rol=p['rol'], inst=p.get('inst'))


def requiere(*roles):
    def dep(u: Usuario = Depends(usuario_actual)):
        if u.rol not in roles:
            raise HTTPException(403, 'Sin permiso')
        return u
    return dep


def auditar(db, u: Usuario | None, accion: str, request: Request, **detalle):
    db.add(Auditoria(usuario_id=u.id if u else None, accion=accion, detalle=detalle, ip=ip_cliente(request)))


def corrida_o_404(db, corrida_id: int | None):
    c = db.get(Corrida, corrida_id) if corrida_id else ultima_corrida(db)
    if not c:
        raise HTTPException(404, 'No hay corridas todavía')
    return c


def _parcelas_visibles(db, u: Usuario):
    q = db.query(Parcela).join(Agricultor)
    if u.rol != 'superadmin':
        q = q.filter(Agricultor.institucion_id == u.inst)
    return q


def _parcela_json(p: Parcela, r: RiesgoParcelaDia | None):
    return dict(id=p.id, nombre=p.nombre, lat=p.lat, lon=p.lon, altitud=round(p.altitud), variedad=p.variedad,
                clase=p.clase, caserio=p.caserio.nombre if p.caserio else None,
                distrito=p.caserio.distrito if p.caserio else None,
                agricultor=(p.agricultor.nombre or f'Productor ···{p.agricultor.telefono_ultimos4}'),
                idioma=p.agricultor.idioma, activo=p.agricultor.activo,
                nivel=r.nivel if r else None, acumulado=r.acumulado if r else None,
                nivel_base=r.resultado_base['rancha']['nivel'] if r else None,
                ventana=(r.resultado.get('ventana') or [None])[0] if r else None,
                helada=r.resultado.get('helada') if r else None)
