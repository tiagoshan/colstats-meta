"""Orquestación de las 4 etapas: extract -> transform -> validate -> load.

La validación va ANTES de la carga: si los datos no son válidos nunca llegan a fact_indicador.
El run queda en estado "ok" solo cuando la carga termina.

Cada paso_* es una función independiente para que Airflow pueda llamarla como tarea.
Uso por consola:
    python -m colstats.etl.pipeline init-db
    python -m colstats.etl.pipeline seed-demo
    python -m colstats.etl.pipeline clear-demo
    python -m colstats.etl.pipeline run <fuente_id>
"""
import argparse
import logging

from sqlalchemy import delete, func, insert, select, update

from .. import config
from ..db import ahora, get_engine, init_db
from ..indicadores import INDICADORES
from ..models import etl_run_log, raw_carga, stg_indicador
from . import extract, load, transform
from .demo import cargar_demo
from .sources import obtener_fuente

log = logging.getLogger("colstats.etl")


def _registrar(engine, run_id: int, **campos) -> None:
    with engine.begin() as conn:
        conn.execute(update(etl_run_log).where(etl_run_log.c.run_id == run_id).values(**campos))


def paso_extraer(fuente_id: str, engine=None) -> int:
    """Crea el registro del run, descarga y guarda raw. Devuelve run_id."""
    engine = engine or get_engine()
    source = obtener_fuente(fuente_id)
    with engine.begin() as conn:
        res = conn.execute(insert(etl_run_log).values(
            fuente_id=fuente_id, inicio=ahora(), estado="corriendo"))
        run_id = res.inserted_primary_key[0]
    try:
        leidas = extract.extraer(engine, source, run_id)
    except Exception as exc:
        _registrar(engine, run_id, estado="error", fin=ahora(), mensaje=f"extract: {exc}")
        raise
    _registrar(engine, run_id, filas_leidas=leidas)
    return run_id


def paso_transformar(fuente_id: str, run_id: int, engine=None) -> int:
    engine = engine or get_engine()
    source = obtener_fuente(fuente_id)
    try:
        limpias, rechazadas = transform.transformar(engine, source, run_id)
    except Exception as exc:
        _registrar(engine, run_id, estado="error", fin=ahora(), mensaje=f"transform: {exc}")
        raise
    _registrar(engine, run_id, filas_rechazadas=rechazadas)
    return run_id


def paso_validar(fuente_id: str, run_id: int, engine=None) -> int:
    """Revisa stg_indicador antes de cargar. Falla (y deja el run en error) si no hay filas
    o hay valores fuera de rango."""
    engine = engine or get_engine()
    source = obtener_fuente(fuente_id)
    rango = INDICADORES[source["indicador_id"]]
    try:
        with engine.connect() as conn:
            n, vmin, vmax = conn.execute(
                select(func.count(), func.min(stg_indicador.c.valor), func.max(stg_indicador.c.valor))
                .where(stg_indicador.c.run_id == run_id)
            ).one()
        if n == 0:
            raise ValueError("No se cargó ninguna fila válida.")
        if vmin < rango["rango_min"] or vmax > rango["rango_max"]:
            raise ValueError(
                f"Valores fuera de rango [{rango['rango_min']}, {rango['rango_max']}]: "
                f"min={vmin}, max={vmax}")
    except Exception as exc:
        _registrar(engine, run_id, estado="error", fin=ahora(), mensaje=f"validate: {exc}")
        raise
    return run_id


def paso_cargar(fuente_id: str, run_id: int, engine=None) -> int:
    """Upsert a fact_indicador. Si termina bien marca el run como ok y poda el historial."""
    engine = engine or get_engine()
    source = obtener_fuente(fuente_id)
    try:
        cargadas = load.cargar_hechos(engine, source, run_id)
    except Exception as exc:
        _registrar(engine, run_id, estado="error", fin=ahora(), mensaje=f"load: {exc}")
        raise
    _registrar(engine, run_id, filas_cargadas=cargadas, estado="ok", fin=ahora(), mensaje=None)
    limpiar_historial(engine, fuente_id)
    return run_id


def limpiar_historial(engine, fuente_id: str, conservar: int | None = None) -> int:
    """Borra raw_carga y stg_indicador de las corridas antiguas de la fuente (deja las últimas N).
    El registro en etl_run_log se conserva. Devuelve cuántas corridas se podaron."""
    conservar = conservar or config.RETENER_CORRIDAS
    with engine.begin() as conn:
        ids = [r[0] for r in conn.execute(
            select(etl_run_log.c.run_id).where(etl_run_log.c.fuente_id == fuente_id)
            .order_by(etl_run_log.c.run_id.desc())
        ).all()]
        viejos = ids[conservar:]
        if viejos:
            conn.execute(delete(raw_carga).where(raw_carga.c.run_id.in_(viejos)))
            conn.execute(delete(stg_indicador).where(stg_indicador.c.run_id.in_(viejos)))
    return len(viejos)


def correr(fuente_id: str, engine=None) -> int:
    engine = engine or get_engine()
    run_id = paso_extraer(fuente_id, engine)
    paso_transformar(fuente_id, run_id, engine)
    paso_validar(fuente_id, run_id, engine)
    paso_cargar(fuente_id, run_id, engine)
    return run_id


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="colstats.etl.pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="Crea esquema y tablas")
    sub.add_parser("seed-demo", help="Carga datos sintéticos de demostración")
    sub.add_parser("clear-demo", help="Elimina los datos sintéticos de demostración")
    run = sub.add_parser("run", help="Corre el pipeline de una fuente")
    run.add_argument("fuente_id")
    args = parser.parse_args()

    engine = get_engine()
    init_db(engine)
    if args.cmd == "init-db":
        log.info("Base de datos lista.")
    elif args.cmd == "seed-demo":
        log.info("Filas demo cargadas: %s", cargar_demo(engine))
    elif args.cmd == "clear-demo":
        load.limpiar_demo(engine)
        log.info("Datos demo eliminados.")
    else:
        log.info("Run %s terminado.", correr(args.fuente_id, engine))


if __name__ == "__main__":
    main()
