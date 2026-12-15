"""Fuentes de datos abiertos (API Socrata de datos.gov.co).

Para activar una fuente real:
  1. Busca el dataset en https://www.datos.gov.co y copia su identificador
     (8 caracteres, tipo "abcd-1234") en `dataset_id`.
  2. Abre el dataset > "API" y revisa los nombres de las columnas; ajústalos en `columnas`.
  3. Corre: python -m colstats.etl.pipeline run <fuente_id>

Mientras `dataset_id` sea None la fuente se ignora (y Airflow no crea su DAG).

Fuentes que no están en Socrata (p. ej. el DANE) usan `"archivo"`: un CSV en `colstats/data/`
con las columnas indicadas en `columnas`. Ver `colstats/data/LEEME.md`.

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
        "url": "https://www.dane.gov.co/estadisticas-por-tema/demografia-y-poblacion/proyecciones-de-poblacion",
        "es_demo": False,
        # El DANE no publica esto en Socrata: se lee un CSV local (ver colstats/data/LEEME.md).
        "archivo": "dane_poblacion_meta.csv",
        "indicador_id": "poblacion",
        # nombres de columna en el archivo -> nombres internos
        "columnas": {"divipola": "divipola", "anio": "anio", "valor": "poblacion"},
    },
    {
        "fuente_id": "dane_pobreza",
        "nombre": "Pobreza multidimensional municipal (estimación SAE)",
        "entidad": "DANE",
        "url": "https://sitios.dane.gov.co/EstimacionesModeloSAE/",
        "es_demo": False,
        # Estimaciones de modelo (áreas pequeñas) 2022 y 2024; ver colstats/data/LEEME.md.
        "archivo": "dane_pobreza_meta.csv",
        "indicador_id": "pobreza_multidimensional",
        "columnas": {"divipola": "divipola", "anio": "anio", "valor": "pobreza_multidimensional"},
    },
    {
        "fuente_id": "minsalud_contributivo",
        "nombre": "Afiliados a salud por régimen (contributivo)",
        "entidad": "Ministerio de Salud y Protección Social",
        "url": "https://www.datos.gov.co/d/hn4i-593p",
        "es_demo": False,
        # Un solo corte (abril de 2022). El dataset viene por régimen; el % se calcula aparte
        # y se guarda en un CSV local (ver colstats/data/LEEME.md).
        "archivo": "minsalud_contributivo_meta.csv",
        "indicador_id": "afiliados_contributivo",
        "columnas": {"divipola": "divipola", "anio": "anio", "valor": "afiliados_contributivo"},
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
    return [s for s in SOCRATA_SOURCES if s.get("dataset_id") or s.get("archivo")]


def obtener_fuente(fuente_id: str) -> dict:
    for s in SOCRATA_SOURCES:
        if s["fuente_id"] == fuente_id:
            return s
    raise KeyError(f"Fuente desconocida: {fuente_id}")


def indicador_de(source: dict) -> dict:
    return {"indicador_id": source["indicador_id"], **INDICADORES[source["indicador_id"]]}
