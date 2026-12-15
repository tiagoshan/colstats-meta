def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json["estado"] == "ok"


def test_indicadores_y_territorios(client):
    ind = client.get("/api/v1/indicadores").json
    assert {i["indicador_id"] for i in ind} >= {"poblacion", "cobertura_neta"}
    munis = client.get("/api/v1/territorios?nivel=municipio").json
    assert len(munis) == 29


def test_ranking_ordenado_y_paginado(client):
    r = client.get("/api/v1/ranking?indicador=poblacion&anio=2024&limit=5").json
    assert r["total"] == 29 and len(r["items"]) == 5
    assert r["items"][0]["nombre"] == "Villavicencio"
    valores = [i["valor"] for i in r["items"]]
    assert valores == sorted(valores, reverse=True)


def test_serie_incluye_promedio(client):
    r = client.get("/api/v1/indicadores/cobertura_neta/serie?divipola=50001").json
    assert len(r["serie"]) == len(r["promedio_meta"]) > 1


def test_perfil_municipio(client):
    r = client.get("/api/v1/municipios/50001").json
    assert r["territorio"]["nombre"] == "Villavicencio"
    assert len(r["similares"]) == 5
    assert all(0 <= i["percentil"] <= 100 for i in r["indicadores"])
    assert "50001" not in {s["divipola"] for s in r["similares"]}


def test_errores_claros(client):
    assert client.get("/api/v1/ranking").status_code == 400
    assert client.get("/api/v1/ranking?indicador=nada").status_code == 404
    assert client.get("/api/v1/ranking?indicador=poblacion&anio=abc").status_code == 400
    assert client.get("/api/v1/municipios/99999").status_code == 404


def test_estado_marca_demo(client):
    assert client.get("/api/v1/estado").json["demo"] is True


# --- Paginación, comparar, perfil, estado ------------------------------------------

def test_ranking_valida_limit_y_offset(client):
    assert client.get("/api/v1/ranking?indicador=poblacion&limit=0").status_code == 400
    assert client.get("/api/v1/ranking?indicador=poblacion&limit=-1").status_code == 400
    assert client.get("/api/v1/ranking?indicador=poblacion&offset=-5").status_code == 400
    assert client.get("/api/v1/ranking?indicador=poblacion&limit=x").status_code == 400
    r = client.get("/api/v1/ranking?indicador=poblacion&limit=9999").json
    assert r["total"] == 29 and len(r["items"]) == 29  # tope 500, hay 29


def test_ranking_paginas_son_consecutivas(client):
    p1 = client.get("/api/v1/ranking?indicador=poblacion&limit=10&offset=0").json["items"]
    p2 = client.get("/api/v1/ranking?indicador=poblacion&limit=10&offset=10").json["items"]
    assert [i["posicion"] for i in p1 + p2] == list(range(1, 21))
    assert client.get("/api/v1/ranking?indicador=poblacion&offset=100").json["items"] == []


def test_comparar_devuelve_series_y_limita_cantidad(client):
    r = client.get("/api/v1/comparar?indicador=poblacion&divipola=50001,50006,50001,99999").json
    assert [m["divipola"] for m in r] == ["50001", "50006"]  # sin repetidos ni inexistentes
    assert all(len(m["serie"]) > 1 and m["promedio_meta"] for m in r)
    muchos = ",".join(f"{50000 + i}" for i in range(1, 12))
    assert client.get(f"/api/v1/comparar?indicador=poblacion&divipola={muchos}").status_code == 400


def test_perfil_usa_el_ultimo_anio_de_cada_indicador(client, engine):
    from sqlalchemy import delete
    from colstats.models import fact_indicador as fa
    with engine.begin() as c:  # cobertura_neta solo llega hasta 2022
        c.execute(delete(fa).where(fa.c.indicador_id == "cobertura_neta", fa.c.anio > 2022))
    r = client.get("/api/v1/municipios/50001").json
    por_id = {i["indicador_id"]: i for i in r["indicadores"]}
    assert por_id["cobertura_neta"]["anio"] == 2022
    assert por_id["poblacion"]["anio"] == 2024 and r["anio"] == 2024
    # con año explícito se mantiene el comportamiento exacto
    explicito = client.get("/api/v1/municipios/50001?anio=2024").json
    assert "cobertura_neta" not in {i["indicador_id"] for i in explicito["indicadores"]}
    assert client.get("/api/v1/municipios/50001?anio=1999").status_code == 404


def test_similares_con_un_solo_municipio_no_falla():
    import pandas as pd
    from colstats.web.services import _similares
    pivot = pd.DataFrame({"poblacion": [1000.0], "cobertura_neta": [90.0]}, index=["50001"])
    assert _similares(pivot, "50001", {}) == []


def test_health_avisa_cuando_una_fuente_falla(client, engine):
    from colstats.db import ahora
    from colstats.models import etl_run_log
    assert client.get("/health").json["estado"] == "ok"
    with engine.begin() as c:
        c.execute(etl_run_log.insert().values(
            fuente_id="men_cobertura", inicio=ahora(), fin=ahora(), estado="error", mensaje="validate: x"))
        # una corrida posterior OK de OTRA fuente no debe ocultar el error
        c.execute(etl_run_log.insert().values(
            fuente_id="dane_poblacion", inicio=ahora(), fin=ahora(), estado="ok"))
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json["estado"] == "degradado" and r.json["fuentes_con_error"] == ["men_cobertura"]
    est = client.get("/api/v1/estado").json
    assert {c["fuente_id"] for c in est["ultimas_corridas"]} == {"men_cobertura", "dane_poblacion"}


def test_estado_demo_se_apaga_sin_cifras_sinteticas(client, engine):
    from colstats.etl import load
    e = client.get("/api/v1/estado").json
    assert e["demo"] is True and "poblacion" in e["indicadores_demo"]
    load.limpiar_demo(engine)
    e = client.get("/api/v1/estado").json
    assert e["demo"] is False and e["indicadores_demo"] == []


def test_grupos_cubre_a_todos_los_municipios_una_sola_vez(client):
    r = client.get("/api/v1/grupos")
    assert r.status_code == 200
    d = r.json
    codigos = [m["divipola"] for g in d["grupos"] for m in g["municipios"]]
    assert len(codigos) == d["n_municipios"] == len(set(codigos))
    assert d["k"] == len(d["grupos"]) and 2 <= d["k"] <= 6
    assert sum(g["tamano"] for g in d["grupos"]) == d["n_municipios"]
    assert -1 <= d["silueta"] <= 1
    tamanos = [g["tamano"] for g in d["grupos"]]
    assert tamanos == sorted(tamanos, reverse=True)


def test_grupos_es_determinista_y_respeta_k(client):
    assert client.get("/api/v1/grupos").json == client.get("/api/v1/grupos").json
    assert client.get("/api/v1/grupos?k=3").json["k"] == 3


def test_grupos_valida_parametros(client):
    assert client.get("/api/v1/grupos?k=abc").status_code == 400
    assert client.get("/api/v1/grupos?k=1").status_code == 400
    assert client.get("/api/v1/grupos?k=9").status_code == 400
    assert client.get("/api/v1/grupos?anio=x").status_code == 400
    assert client.get("/api/v1/grupos?anio=1999").status_code == 404


def test_grupos_separa_perfiles_claramente_distintos():
    import numpy as np
    from colstats.web.services import _kmeans, _silueta
    rng = np.random.default_rng(1)
    X = np.vstack([rng.normal(-3, 0.2, (10, 2)), rng.normal(3, 0.2, (10, 2))])
    et, _ = _kmeans(X, 2)
    assert len(set(et[:10])) == 1 and len(set(et[10:])) == 1 and et[0] != et[10]
    assert _silueta(X, et) > 0.9
