"""Tablas del proyecto (SQLAlchemy Core). Compatible con SQLAlchemy 1.4 y 2.x."""
from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, MetaData,
    String, Table, Text, UniqueConstraint, func,
)

from .config import DB_SCHEMA

metadata = MetaData(schema=DB_SCHEMA)


def _fk(columna: str) -> ForeignKey:
    return ForeignKey(f"{DB_SCHEMA}.{columna}" if DB_SCHEMA else columna)


# --- Capa core: lo que lee la API -------------------------------------------
dim_territorio = Table(
    "dim_territorio", metadata,
    Column("divipola", String(5), primary_key=True),
    Column("nombre", String(120), nullable=False),
    Column("nivel", String(20), nullable=False),  # departamento | municipio
    Column("divipola_depto", String(2), nullable=False),
)

dim_indicador = Table(
    "dim_indicador", metadata,
    Column("indicador_id", String(60), primary_key=True),
    Column("nombre", String(120), nullable=False),
    Column("categoria", String(60), nullable=False),
    Column("unidad", String(30), nullable=False),
    Column("descripcion", Text),
    Column("mayor_es_mejor", Boolean),  # NULL = neutro (ej. población)
    Column("rango_min", Float),
    Column("rango_max", Float),
)

dim_fuente = Table(
    "dim_fuente", metadata,
    Column("fuente_id", String(60), primary_key=True),
    Column("nombre", String(160), nullable=False),
    Column("entidad", String(120)),
    Column("url", Text),
    Column("es_demo", Boolean, nullable=False, default=False),
    Column("ultima_descarga", DateTime),
)

fact_indicador = Table(
    "fact_indicador", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("divipola", String(5), _fk("dim_territorio.divipola"), nullable=False),
    Column("indicador_id", String(60), _fk("dim_indicador.indicador_id"), nullable=False),
    Column("anio", Integer, nullable=False),
    Column("valor", Float, nullable=False),
    Column("fuente_id", String(60), _fk("dim_fuente.fuente_id"), nullable=False),
    Column("actualizado_en", DateTime, server_default=func.now()),
    UniqueConstraint("divipola", "indicador_id", "anio", name="uq_fact_indicador"),
    Index("ix_fact_ind_anio_div", "indicador_id", "anio", "divipola"),
)

# --- Capas raw y staging del pipeline ----------------------------------------
etl_run_log = Table(
    "etl_run_log", metadata,
    Column("run_id", Integer, primary_key=True, autoincrement=True),
    Column("fuente_id", String(60), nullable=False),
    Column("inicio", DateTime, nullable=False),
    Column("fin", DateTime),
    Column("filas_leidas", Integer, default=0),
    Column("filas_rechazadas", Integer, default=0),
    Column("filas_cargadas", Integer, default=0),
    Column("estado", String(20), nullable=False),  # corriendo | ok | error
    Column("mensaje", Text),
)

raw_carga = Table(
    "raw_carga", metadata,
    Column("run_id", Integer, primary_key=True, autoincrement=False),
    Column("fuente_id", String(60), nullable=False),
    Column("cargado_en", DateTime, nullable=False),
    Column("payload", Text, nullable=False),  # JSON tal cual llegó de la API
)

stg_indicador = Table(
    "stg_indicador", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("run_id", Integer, nullable=False, index=True),
    Column("divipola", String(5), nullable=False),
    Column("anio", Integer, nullable=False),
    Column("valor", Float, nullable=False),
)
