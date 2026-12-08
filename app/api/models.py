"""Modelo de datos. En local usa SQLite con lat/lon; en producción, PostgreSQL + PostGIS
(las columnas lat/lon se materializan como geometría Point, ver docs/DATOS.md)."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def ahora():
    return datetime.now(timezone.utc)


class Institucion(Base):
    __tablename__ = 'institucion'
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    tipo: Mapped[str] = mapped_column(String(40), default='asociacion')
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class UsuarioPanel(Base):
    __tablename__ = 'usuario_panel'
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    rol: Mapped[str] = mapped_column(String(20))           # superadmin | admin | tecnico
    password_hash: Mapped[str] = mapped_column(String(255))
    institucion_id: Mapped[int | None] = mapped_column(ForeignKey('institucion.id'), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    fallos_login: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Caserio(Base):
    __tablename__ = 'caserio'
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    distrito: Mapped[str] = mapped_column(String(80))
    provincia: Mapped[str] = mapped_column(String(80))
    ubigeo: Mapped[str | None] = mapped_column(String(10), nullable=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    altitud: Mapped[float | None] = mapped_column(Float, nullable=True)
    verificado: Mapped[bool] = mapped_column(Boolean, default=False)


class Agricultor(Base):
    __tablename__ = 'agricultor'
    id: Mapped[int] = mapped_column(primary_key=True)
    telefono_cifrado: Mapped[str] = mapped_column(Text)                  # Fernet (AES-128-CBC + HMAC)
    telefono_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)   # HMAC-SHA256 para buscar
    telefono_ultimos4: Mapped[str] = mapped_column(String(4))
    nombre: Mapped[str | None] = mapped_column(String(120), nullable=True)
    idioma: Mapped[str] = mapped_column(String(2), default='es')          # es | qu
    consentimiento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    institucion_id: Mapped[int | None] = mapped_column(ForeignKey('institucion.id'), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    quiere_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    estado_bot: Mapped[str] = mapped_column(String(40), default='nuevo')
    datos_bot: Mapped[dict] = mapped_column(JSON, default=dict)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
    parcelas: Mapped[list['Parcela']] = relationship(back_populates='agricultor')


class Parcela(Base):
    __tablename__ = 'parcela'
    id: Mapped[int] = mapped_column(primary_key=True)
    agricultor_id: Mapped[int] = mapped_column(ForeignKey('agricultor.id'))
    nombre: Mapped[str] = mapped_column(String(80), default='Mi chacra')
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    caserio_id: Mapped[int | None] = mapped_column(ForeignKey('caserio.id'), nullable=True)
    pixel_i: Mapped[int] = mapped_column(Integer)
    pixel_j: Mapped[int] = mapped_column(Integer)
    altitud: Mapped[float] = mapped_column(Float)
    variedad: Mapped[str] = mapped_column(String(30), default='yungay')
    clase: Mapped[str] = mapped_column(String(2), default='S')             # S | MS | MR
    fecha_siembra: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agricultor: Mapped[Agricultor] = relationship(back_populates='parcelas')
    caserio: Mapped[Caserio | None] = relationship()


class Corrida(Base):
    __tablename__ = 'corrida'
    id: Mapped[int] = mapped_column(primary_key=True)
    fuente: Mapped[str] = mapped_column(String(20))                       # actual | historico | cache
    gfs_desde: Mapped[str] = mapped_column(String(10))                    # YYYYMMDDHH UTC
    gfs_hasta: Mapped[str] = mapped_column(String(10))
    referencia: Mapped[str] = mapped_column(String(10))                   # "ahora" de la corrida (UTC)
    estado: Mapped[str] = mapped_column(String(20), default='ok')
    ruta_npz: Mapped[str] = mapped_column(String(255))
    nota: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class RiesgoParcelaDia(Base):
    __tablename__ = 'riesgo_parcela'
    __table_args__ = (UniqueConstraint('corrida_id', 'parcela_id'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    corrida_id: Mapped[int] = mapped_column(ForeignKey('corrida.id'), index=True)
    parcela_id: Mapped[int] = mapped_column(ForeignKey('parcela.id'), index=True)
    nivel: Mapped[str] = mapped_column(String(20))
    acumulado: Mapped[float] = mapped_column(Float)
    resultado: Mapped[dict] = mapped_column(JSON)          # modelo 3 km: rancha, días, porqué, ventana, helada
    resultado_base: Mapped[dict] = mapped_column(JSON)     # misma lógica con GFS 27 km sin modelo
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Aplicacion(Base):
    __tablename__ = 'aplicacion'
    id: Mapped[int] = mapped_column(primary_key=True)
    parcela_id: Mapped[int] = mapped_column(ForeignKey('parcela.id'), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fuente: Mapped[str] = mapped_column(String(20))        # whatsapp | tecnico


class ReporteCampo(Base):
    __tablename__ = 'reporte_campo'
    id: Mapped[int] = mapped_column(primary_key=True)
    agricultor_id: Mapped[int] = mapped_column(ForeignKey('agricultor.id'))
    parcela_id: Mapped[int | None] = mapped_column(ForeignKey('parcela.id'), nullable=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    tipo: Mapped[str] = mapped_column(String(20))          # rancha | helada | otro
    foto: Mapped[str | None] = mapped_column(String(255), nullable=True)
    diagnostico: Mapped[str | None] = mapped_column(String(40), nullable=True)
    probabilidad: Mapped[float | None] = mapped_column(Float, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), default='pendiente')   # pendiente | confirmado | descartado
    validado_por: Mapped[int | None] = mapped_column(ForeignKey('usuario_panel.id'), nullable=True)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class AlertaVecinal(Base):
    __tablename__ = 'alerta_vecinal'
    id: Mapped[int] = mapped_column(primary_key=True)
    reporte_id: Mapped[int] = mapped_column(ForeignKey('reporte_campo.id'))
    parcela_id: Mapped[int] = mapped_column(ForeignKey('parcela.id'))
    distancia_km: Mapped[float] = mapped_column(Float)
    rumbo_viento: Mapped[float] = mapped_column(Float)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Mensaje(Base):
    __tablename__ = 'mensaje'
    id: Mapped[int] = mapped_column(primary_key=True)
    agricultor_id: Mapped[int | None] = mapped_column(ForeignKey('agricultor.id'), nullable=True, index=True)
    direccion: Mapped[str] = mapped_column(String(3))      # in | out
    canal: Mapped[str] = mapped_column(String(20))
    plantilla: Mapped[str | None] = mapped_column(String(40), nullable=True)
    texto: Mapped[str] = mapped_column(Text)
    costo_usd: Mapped[float] = mapped_column(Float, default=0.0)
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # imagen, pie, botones, en_cola
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Plantilla(Base):
    __tablename__ = 'plantilla'
    __table_args__ = (UniqueConstraint('clave', 'idioma'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40))
    idioma: Mapped[str] = mapped_column(String(2))
    texto: Mapped[str] = mapped_column(Text)
    validado: Mapped[bool] = mapped_column(Boolean, default=False)   # qu: validada por hablante nativo


class Auditoria(Base):
    __tablename__ = 'auditoria'
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accion: Mapped[str] = mapped_column(String(60))
    detalle: Mapped[dict] = mapped_column(JSON, default=dict)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    creado: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
