"""DAGs de ColStats: uno por fuente activa (con dataset_id) + uno manual para datos demo.

Cada DAG repite la misma forma: extract -> transform -> validate -> load
(se valida antes de cargar, para que datos inválidos no lleguen a fact_indicador).
Los datos intermedios viven en la base (raw_carga / stg_indicador); entre tareas solo viaja el run_id.
"""
from datetime import datetime, timedelta

from airflow.decorators import dag, task

from colstats.db import get_engine, init_db
from colstats.etl import pipeline
from colstats.etl.demo import cargar_demo
from colstats.etl.sources import fuentes_activas

ARGS = {"retries": 3, "retry_delay": timedelta(minutes=5)}


def crear_dag(source: dict):
    fuente_id = source["fuente_id"]

    @dag(dag_id=f"colstats_{fuente_id}", schedule="@weekly", start_date=datetime(2026, 1, 1),
         catchup=False, default_args=ARGS, tags=["colstats", "etl"])
    def _dag():
        @task
        def extract() -> int:
            init_db()
            return pipeline.paso_extraer(fuente_id)

        @task
        def transform(run_id: int) -> int:
            return pipeline.paso_transformar(fuente_id, run_id)

        @task
        def validate(run_id: int) -> int:
            return pipeline.paso_validar(fuente_id, run_id)

        @task
        def load(run_id: int) -> int:
            return pipeline.paso_cargar(fuente_id, run_id)

        load(validate(transform(extract())))

    return _dag()


for _s in fuentes_activas():
    globals()[f"dag_{_s['fuente_id']}"] = crear_dag(_s)


@dag(dag_id="colstats_demo_seed", schedule=None, start_date=datetime(2026, 1, 1),
     catchup=False, tags=["colstats", "demo"])
def demo_seed():
    @task
    def sembrar() -> int:
        engine = get_engine()
        init_db(engine)
        return cargar_demo(engine)

    sembrar()


dag_demo_seed = demo_seed()
