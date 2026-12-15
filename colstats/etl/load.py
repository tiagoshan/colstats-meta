"""Carga: upsert idempotente de dimensiones y hechos. Recargar no duplica filas."""
from sqlalchemy import delete, func, select

from .. import config
from ..db import ahora
from ..indicadores import INDICADORES
from ..models import (
    dim_fuente, dim_indicador, dim_territorio, fact_indicador, stg_indicador,
)
from ..territorios import MUNICIPIOS_META
from .sources import FUENTE_DEMO

LOTE = 1000


def _insert(engine):
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert


def _upsert(engine, conn, tabla, filas: list[dict], llaves: list[str]) -> None:
    if not filas:
        return
    insert = _insert(engine)
    columnas = [c for c in filas[0] if c not in llaves]
    for i in range(0, len(filas), LOTE):
        stmt = insert(tabla)
        stmt = stmt.on_conflict_do_update(
            index_elements=llaves,
            set_={c: getattr(stmt.excluded, c) for c in columnas},
        )
        conn.execute(stmt, filas[i:i + LOTE])


def cargar_dimensiones(engine, conn, source: dict) -> None:
    territorios = [{
        "divipola": config.DEPARTAMENTO_COD, "nombre": config.DEPARTAMENTO_NOMBRE,
        "nivel": "departamento", "divipola_depto": config.DEPARTAMENTO_COD,
    }] + [
        {"divipola": cod, "nombre": nombre, "nivel": "municipio",
         "divipola_depto": config.DEPARTAMENTO_COD}
        for cod, nombre in MUNICIPIOS_META.items()
    ]
    _upsert(engine, conn, dim_territorio, territorios, ["divipola"])

    ind = {"indicador_id": source["indicador_id"], **INDICADORES[source["indicador_id"]]}
    _upsert(engine, conn, dim_indicador, [ind], ["indicador_id"])

    fuente = {
        "fuente_id": source["fuente_id"], "nombre": source["nombre"],
        "entidad": source.get("entidad"), "url": source.get("url"),
        "es_demo": bool(source.get("es_demo", False)), "ultima_descarga": ahora(),
    }
    _upsert(engine, conn, dim_fuente, [fuente], ["fuente_id"])


def _borrar_demo(conn, indicador_id: str | None = None) -> None:
    """Quita hechos demo (de un indicador, o todos). Si ya no queda ninguno, quita la fuente demo."""
    demo = FUENTE_DEMO["fuente_id"]
    stmt = delete(fact_indicador).where(fact_indicador.c.fuente_id == demo)
    if indicador_id:
        stmt = stmt.where(fact_indicador.c.indicador_id == indicador_id)
    conn.execute(stmt)
    quedan = conn.execute(
        select(func.count()).select_from(fact_indicador).where(fact_indicador.c.fuente_id == demo)
    ).scalar_one()
    if quedan == 0:
        conn.execute(delete(dim_fuente).where(dim_fuente.c.fuente_id == demo))


def limpiar_demo(engine) -> None:
    """Elimina todos los datos sintéticos (hechos y fuente demo)."""
    with engine.begin() as conn:
        _borrar_demo(conn)


def indicadores_con_datos_reales(conn) -> set[str]:
    filas = conn.execute(
        select(fact_indicador.c.indicador_id).distinct()
        .where(fact_indicador.c.fuente_id != FUENTE_DEMO["fuente_id"])
    ).all()
    return {f[0] for f in filas}


def cargar_hechos(engine, source: dict, run_id: int) -> int:
    """Pasa stg_indicador (de este run) a fact_indicador con ON CONFLICT DO UPDATE.

    Una fuente real reemplaza los datos demo de su indicador, para no mezclar cifras
    sintéticas con reales (los años que la fuente real no trae quedan vacíos).
    """
    with engine.begin() as conn:
        cargar_dimensiones(engine, conn, source)
        if not source.get("es_demo"):
            _borrar_demo(conn, source["indicador_id"])
        filas = conn.execute(
            select(stg_indicador.c.divipola, stg_indicador.c.anio, stg_indicador.c.valor)
            .where(stg_indicador.c.run_id == run_id)
        ).all()
        hechos = [
            {"divipola": f.divipola, "indicador_id": source["indicador_id"], "anio": f.anio,
             "valor": f.valor, "fuente_id": source["fuente_id"], "actualizado_en": ahora()}
            for f in filas
        ]
        _upsert(engine, conn, fact_indicador, hechos, ["divipola", "indicador_id", "anio"])
    return len(hechos)


def contar_hechos(engine, indicador_id: str) -> int:
    with engine.connect() as conn:
        return conn.execute(
            select(func.count()).select_from(fact_indicador)
            .where(fact_indicador.c.indicador_id == indicador_id)
        ).scalar_one()
