"""Extracción: descarga la API de datos.gov.co (Socrata) y guarda el JSON crudo en raw_carga."""
import csv
import json
from pathlib import Path

import requests
from sqlalchemy import insert

from .. import config
from ..db import ahora
from ..models import raw_carga

PAGE_SIZE = 50_000
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def leer_archivo(source: dict) -> list[dict]:
    """Lee un CSV local (fuentes que no están en Socrata) y deja solo el Meta."""
    ruta = DATA_DIR / source["archivo"]
    if not ruta.is_file():
        raise FileNotFoundError(f"No existe el archivo de la fuente '{source['fuente_id']}': {ruta}")
    col = source["columnas"]["divipola"]
    with ruta.open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if str(r[col]).startswith(config.DEPARTAMENTO_COD)]


def filtro_where(source: dict) -> str:
    """Cláusula $where que deja solo el Meta (códigos DIVIPOLA que empiezan por 50).

    - Columna de texto: starts_with(col, '50').
    - Columna numérica ("divipola_tipo": "numero"): Socrata no admite starts_with sobre números,
      así que se usa el rango [50000, 51000).
    - "where" en la fuente reemplaza el filtro automático.
    """
    if source.get("where"):
        return source["where"]
    col = source["columnas"]["divipola"]
    depto = config.DEPARTAMENTO_COD
    if source.get("divipola_tipo", "texto") == "numero":
        inicio = int(depto) * 1000
        return f"{col} >= {inicio} AND {col} < {inicio + 1000}"
    return f"starts_with({col}, '{depto}')"


def descargar_socrata(source: dict, session=None, page_size: int = PAGE_SIZE) -> list[dict]:
    """Pagina con $limit/$offset y filtra solo el Meta."""
    dataset_id = source.get("dataset_id")
    if not dataset_id:
        raise ValueError(
            f"La fuente '{source['fuente_id']}' no tiene dataset_id. "
            "Complétalo en colstats/etl/sources.py."
        )
    sess = session or requests.Session()
    headers = {"X-App-Token": config.SOCRATA_APP_TOKEN} if config.SOCRATA_APP_TOKEN else {}
    url = f"{config.SOCRATA_BASE_URL}/resource/{dataset_id}.json"
    where = filtro_where(source)

    filas: list[dict] = []
    offset = 0
    while True:
        params = {"$limit": page_size, "$offset": offset, "$order": ":id", "$where": where}
        resp = sess.get(url, params=params, headers=headers, timeout=60)
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Socrata respondió {resp.status_code} para '{source['fuente_id']}' "
                f"con $where={where!r}: {resp.text[:300]}. Si la columna del código es numérica "
                "usa \"divipola_tipo\": \"numero\" en sources.py; si el filtro no aplica, define \"where\"."
            )
        pagina = resp.json()
        filas.extend(pagina)
        if len(pagina) < page_size:
            return filas
        offset += page_size


def extraer(engine, source: dict, run_id: int, session=None) -> int:
    """Descarga y guarda el JSON crudo. Devuelve el número de filas leídas."""
    filas = leer_archivo(source) if source.get("archivo") else descargar_socrata(source, session=session)
    with engine.begin() as conn:
        conn.execute(insert(raw_carga).values(
            run_id=run_id,
            fuente_id=source["fuente_id"],
            cargado_en=ahora(),
            payload=json.dumps(filas, ensure_ascii=False),
        ))
    return len(filas)
