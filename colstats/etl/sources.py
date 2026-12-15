"""Fuentes de datos abiertos (API Socrata de datos.gov.co).

Para activar una fuente real:
  1. Busca el dataset en https://www.datos.gov.co y copia su identificador
     (8 caracteres, tipo "abcd-1234") en `dataset_id`.
  2. Abre el dataset > "API" y revisa los nombres de las columnas; ajústalos en `columnas`.
  3. Corre: python -m colstats.etl.pipeline run <fuente_id>

Mientras `dataset_id` sea None la fuente se ignora (y Airflow no crea su DAG).

Opciones opcionales de una fuente:
  - "divipola_tipo": "texto" (por defecto) o "numero". Socrata no permite `starts_with` sobre
    columnas numéricas; con "numero" el filtro del Meta usa un rango (50000 <= codigo < 51000).
  - "where": cláusula $where completa que reemplaza al filtro automático (por ejemplo, si el
    dataset trae el departamento en otra columna).
"""
from ..indicadores import INDICADORES

FUENTE_DEMO = {
    "fuente_id": "demo",
    "nombre": "Datos de demostración (sintéticos)",
    "entidad": "ColStats",
    "url": None,
    "es_demo": True,
}

SOCRATA_SOURCES = [
    {
        "fuente_id": "dane_poblacion",
        "nombre": "Proyecciones de población municipal",
        "entidad": "DANE",
        "url": "https://www.datos.gov.co",
        "es_demo": False,
        "dataset_id": None,  # <- completa con el id del dataset
        "indicador_id": "poblacion",
        # nombres de columna en el dataset original -> nombres internos
        "columnas": {"divipola": "cod_municipio", "anio": "ano", "valor": "poblacion"},
    },
    {
        "fuente_id": "men_cobertura",
        "nombre": "Estadísticas de educación por municipio (cobertura neta)",
        "entidad": "Ministerio de Educación Nacional",
        "url": "https://www.datos.gov.co/d/nudc-7mev",
        "es_demo": False,
        "dataset_id": "nudc-7mev",  # MEN_ESTADISTICAS_EN_EDUCACION_EN_PREESCOLAR, BÁSICA Y MEDIA_POR_MUNICIPIO
        "indicador_id": "cobertura_neta",
        "columnas": {"divipola": "c_digo_municipio", "anio": "a_o", "valor": "cobertura_neta"},
        # El dataset trae los códigos de otros departamentos sin cero a la izquierda (Antioquia = "5001"),
        # y starts_with('50') los confundiría con el Meta. Los del Meta son siempre de 5 dígitos.
        "where": "starts_with(c_digo_municipio, '50') AND length(c_digo_municipio) = 5",
    },
]


def fuentes_activas() -> list[dict]:
    return [s for s in SOCRATA_SOURCES if s.get("dataset_id")]


def obtener_fuente(fuente_id: str) -> dict:
    for s in SOCRATA_SOURCES:
        if s["fuente_id"] == fuente_id:
            return s
    raise KeyError(f"Fuente desconocida: {fuente_id}")


def indicador_de(source: dict) -> dict:
    return {"indicador_id": source["indicador_id"], **INDICADORES[source["indicador_id"]]}
