"""Datos SINTÉTICOS de demostración para que la API y el dashboard funcionen sin conexión.

No son cifras reales. La fuente queda marcada con es_demo=True y la interfaz muestra un aviso.
"""
import numpy as np

from ..indicadores import INDICADORES
from ..territorios import MUNICIPIOS_META
from .load import _upsert, cargar_dimensiones, indicadores_con_datos_reales
from .sources import FUENTE_DEMO
from ..db import ahora
from ..models import fact_indicador

ANIOS = list(range(2018, 2025))


def generar_hechos() -> list[dict]:
    hechos = []
    for cod, nombre in MUNICIPIOS_META.items():
        rng = np.random.default_rng(int(cod))  # determinista por municipio
        if cod == "50001":
            base_pob = 530_000
        else:
            base_pob = float(rng.lognormal(mean=9.8, sigma=0.9))
        crec = rng.uniform(-0.005, 0.02)
        cobertura = rng.uniform(72, 98)
        pobreza = rng.uniform(8, 45) if cod != "50001" else rng.uniform(7, 12)
        contributivo = rng.uniform(10, 55)

        for i, anio in enumerate(ANIOS):
            valores = {
                "poblacion": base_pob * (1 + crec) ** i,
                "cobertura_neta": min(100.0, cobertura + rng.normal(0, 1.2) + 0.2 * i),
                "pobreza_multidimensional": max(0.0, pobreza + rng.normal(0, 1.0) - 0.4 * i),
                "afiliados_contributivo": min(100.0, max(1.0, contributivo + rng.normal(0, 0.8))),
            }
            for ind, valor in valores.items():
                hechos.append({
                    "divipola": cod, "indicador_id": ind, "anio": anio,
                    "valor": round(float(valor), 2 if ind != "poblacion" else 0),
                    "fuente_id": FUENTE_DEMO["fuente_id"], "actualizado_en": ahora(),
                })
    return hechos


def cargar_demo(engine) -> int:
    """Carga datos sintéticos, salvo para indicadores que ya tienen datos reales
    (nunca se pisa una cifra real con una sintética)."""
    from ..models import dim_indicador
    with engine.begin() as conn:
        cargar_dimensiones(engine, conn, {**FUENTE_DEMO, "indicador_id": "poblacion"})
        _upsert(engine, conn, dim_indicador,
                [{"indicador_id": k, **v} for k, v in INDICADORES.items()], ["indicador_id"])
        reales = indicadores_con_datos_reales(conn)
        hechos = [h for h in generar_hechos() if h["indicador_id"] not in reales]
        _upsert(engine, conn, fact_indicador, hechos, ["divipola", "indicador_id", "anio"])
    return len(hechos)
