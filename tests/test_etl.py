import json

import pytest

import pandas as pd
from sqlalchemy import func, select

from colstats.etl import load, pipeline, transform
from colstats.etl.sources import SOCRATA_SOURCES, obtener_fuente
from colstats.models import fact_indicador

# Fuente de prueba: no depende de los nombres de columna del dataset real.
FUENTE = {
    **obtener_fuente("men_cobertura"), "dataset_id": "test-0001", "where": None,
    "columnas": {"divipola": "codigo_municipio", "anio": "a_o", "valor": "cobertura_neta"},
}


def test_limpiar_df_rechaza_lo_invalido():
    df = pd.DataFrame({
        "codigo_municipio": ["50001", "50001", "5006", "05001", "50006", "50006"],
        "a_o": ["2022", "2022", "2022", "2022", "xx", "2023"],
        "cobertura_neta": ["90,5", "91", "88", "70", "80", "abc"],
    })
    limpio, rechazadas = transform.limpiar_df(df, FUENTE["columnas"])
    # 50001 duplicado (queda 1), "5006" -> 05006 no es del Meta, 05001 es Antioquia,
    # año "xx" y valor "abc" son inválidos.
    assert list(limpio["divipola"]) == ["50001"]
    assert rechazadas == 5


def test_pipeline_completo_es_idempotente(engine, monkeypatch):
    filas = [
        {"codigo_municipio": "50001", "a_o": "2023", "cobertura_neta": "95.2"},
        {"codigo_municipio": "50006", "a_o": "2023", "cobertura_neta": "88"},
        {"codigo_municipio": "99999", "a_o": "2023", "cobertura_neta": "50"},
    ]
    monkeypatch.setattr("colstats.etl.extract.descargar_socrata", lambda *a, **k: filas)
    monkeypatch.setattr(pipeline, "obtener_fuente", lambda _id: FUENTE)

    def contar():
        with engine.connect() as c:
            return c.execute(
                select(func.count()).select_from(fact_indicador).where(
                    fact_indicador.c.fuente_id == FUENTE["fuente_id"])
            ).scalar_one()

    pipeline.correr(FUENTE["fuente_id"], engine)
    primera = contar()
    pipeline.correr(FUENTE["fuente_id"], engine)  # recargar no debe duplicar
    assert primera == 2 and contar() == 2
    assert load.contar_hechos(engine, "cobertura_neta") >= 2


# --- Validar antes de cargar, demo vs. real, historial, filtro Socrata -----------

def _preparar(engine, monkeypatch, filas):
    monkeypatch.setattr("colstats.etl.extract.descargar_socrata", lambda *a, **k: filas)
    monkeypatch.setattr(pipeline, "obtener_fuente", lambda _id: FUENTE)


def _hechos(engine, **filtros):
    with engine.connect() as c:
        stmt = select(func.count()).select_from(fact_indicador)
        for col, val in filtros.items():
            stmt = stmt.where(fact_indicador.c[col] == val)
        return c.execute(stmt).scalar_one()


def _ultimo_run(engine):
    from colstats.models import etl_run_log
    with engine.connect() as c:
        return c.execute(select(etl_run_log).order_by(etl_run_log.c.run_id.desc())).mappings().first()


def test_datos_invalidos_no_llegan_a_la_tabla_de_hechos(engine, monkeypatch):
    _preparar(engine, monkeypatch, [
        {"codigo_municipio": "50001", "a_o": "2023", "cobertura_neta": "250"},  # fuera del rango permitido
    ])
    demo_antes = _hechos(engine, indicador_id="cobertura_neta")
    with pytest.raises(ValueError, match="fuera de rango"):
        pipeline.correr(FUENTE["fuente_id"], engine)
    run = _ultimo_run(engine)
    assert run["estado"] == "error" and run["mensaje"].startswith("validate:")
    # no se cargó nada de la fuente real ni se tocaron los datos demo
    assert _hechos(engine, fuente_id=FUENTE["fuente_id"]) == 0
    assert _hechos(engine, indicador_id="cobertura_neta") == demo_antes


def test_fuente_real_reemplaza_demo_del_indicador(engine, monkeypatch):
    _preparar(engine, monkeypatch, [
        {"codigo_municipio": "50001", "a_o": "2023", "cobertura_neta": "95"},
    ])
    pipeline.correr(FUENTE["fuente_id"], engine)
    # cobertura_neta ya es 100 % real: sin filas demo en ese indicador
    assert _hechos(engine, indicador_id="cobertura_neta", fuente_id="demo") == 0
    assert _hechos(engine, indicador_id="cobertura_neta") == 1
    # los demás indicadores siguen siendo demo
    assert _hechos(engine, indicador_id="poblacion", fuente_id="demo") > 0


def test_seed_demo_no_pisa_datos_reales(engine, monkeypatch):
    from colstats.etl.demo import cargar_demo
    _preparar(engine, monkeypatch, [
        {"codigo_municipio": "50001", "a_o": "2023", "cobertura_neta": "95"},
    ])
    pipeline.correr(FUENTE["fuente_id"], engine)
    cargar_demo(engine)  # volver a sembrar
    assert _hechos(engine, indicador_id="cobertura_neta", fuente_id="demo") == 0
    with engine.connect() as c:
        valor = c.execute(select(fact_indicador.c.valor).where(
            fact_indicador.c.indicador_id == "cobertura_neta")).scalar_one()
    assert valor == 95


def test_limpiar_demo_elimina_todo_lo_sintetico(engine):
    from colstats.models import dim_fuente
    load.limpiar_demo(engine)
    assert _hechos(engine) == 0
    with engine.connect() as c:
        assert c.execute(select(func.count()).select_from(dim_fuente)).scalar_one() == 0


def test_historial_se_poda_a_las_ultimas_corridas(engine, monkeypatch):
    from colstats.models import raw_carga, stg_indicador
    _preparar(engine, monkeypatch, [
        {"codigo_municipio": "50001", "a_o": "2023", "cobertura_neta": "95"},
    ])
    for _ in range(5):
        pipeline.correr(FUENTE["fuente_id"], engine)
    with engine.connect() as c:
        raws = c.execute(select(func.count()).select_from(raw_carga)).scalar_one()
        stgs = c.execute(select(func.count(func.distinct(stg_indicador.c.run_id)))).scalar_one()
    assert raws == stgs == 3  # RETENER_CORRIDAS por defecto


def test_filtro_where_segun_tipo_de_columna():
    from colstats.etl.extract import filtro_where
    texto = {"columnas": {"divipola": "cod"}}
    assert filtro_where(texto) == "starts_with(cod, '50')"
    assert filtro_where({**texto, "divipola_tipo": "numero"}) == "cod >= 50000 AND cod < 51000"
    assert filtro_where({**texto, "where": "depto = '50'"}) == "depto = '50'"


class _Resp:
    def __init__(self, status=200, datos=None, texto=""):
        self.status_code, self._datos, self.text = status, datos or [], texto

    def json(self):
        return self._datos


class _Sesion:
    def __init__(self, respuestas):
        self.respuestas, self.llamadas = list(respuestas), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.llamadas.append(params)
        return self.respuestas.pop(0)


def test_descarga_socrata_pagina_y_explica_errores():
    from colstats.etl.extract import descargar_socrata
    sesion = _Sesion([_Resp(datos=[{"a": 1}, {"a": 2}]), _Resp(datos=[{"a": 3}])])
    filas = descargar_socrata(FUENTE, session=sesion, page_size=2)
    assert len(filas) == 3 and [p["$offset"] for p in sesion.llamadas] == [0, 2]

    with pytest.raises(RuntimeError, match="divipola_tipo"):
        descargar_socrata(FUENTE, session=_Sesion([_Resp(status=400, texto="type mismatch")]))


def test_fuente_real_del_men_no_confunde_codigos_de_antioquia_con_los_del_meta():
    from colstats.etl.extract import filtro_where
    real = next(x for x in SOCRATA_SOURCES if x["fuente_id"] == "men_cobertura")
    donde = filtro_where(real)
    # Antioquia llega sin cero a la izquierda ("5001"): el filtro exige 5 dígitos
    assert "length(c_digo_municipio) = 5" in donde and "starts_with" in donde


def test_poblacion_dane_se_lee_del_csv_local_y_cubre_los_29_municipios():
    from colstats.etl.extract import leer_archivo
    from colstats.etl.sources import fuentes_activas, obtener_fuente
    fuente = obtener_fuente("dane_poblacion")
    assert fuente in fuentes_activas()
    filas = leer_archivo(fuente)
    assert len({f["divipola"] for f in filas}) == 29
    assert {int(f["anio"]) for f in filas} == set(range(2011, 2025))
    assert all(f["divipola"].startswith("50") and int(f["poblacion"]) > 0 for f in filas)


def test_pobreza_dane_excluye_estimaciones_poco_confiables():
    from colstats.etl.extract import leer_archivo
    filas = leer_archivo(obtener_fuente("dane_pobreza"))
    assert {int(f["anio"]) for f in filas} == {2022, 2024}
    assert len({f["divipola"] for f in filas if f["anio"] == "2024"}) == 29
    # El Calvario 2022 (88 %, CV alto) no debe cargarse
    assert not any(f["divipola"] == "50245" and f["anio"] == "2022" for f in filas)
    assert all(0 <= float(f["pobreza_multidimensional"]) <= 100 for f in filas)


def test_contributivo_minsalud_es_un_porcentaje_para_los_29_municipios():
    from colstats.etl.extract import leer_archivo
    filas = leer_archivo(obtener_fuente("minsalud_contributivo"))
    assert len({f["divipola"] for f in filas}) == 29 and {f["anio"] for f in filas} == {"2022"}
    assert all(0 <= float(f["afiliados_contributivo"]) <= 100 for f in filas)
