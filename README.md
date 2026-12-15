# ColStats Meta

Explorador de indicadores socioeconómicos de los 29 municipios del Meta (Colombia).
Pipeline de datos abiertos (datos.gov.co / DANE) → PostgreSQL → API Flask → dashboard web en tema claro.

```
datos.gov.co  →  Airflow (semanal)  →  PostgreSQL (raw / staging / core)  →  Flask API  →  Dashboard
              extract → transform → validate → load
```

## Arranque rápido (con Docker)

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec api python -m colstats.etl.pipeline seed-demo   # datos sintéticos de prueba
```

- Dashboard y API: http://localhost:8000
- Airflow: http://localhost:8080  (usuario `admin`; la contraseña sale en `docker compose logs airflow`)

> Los datos de `seed-demo` son **sintéticos** y la interfaz lo avisa con un banner.
> Para usar datos reales, completa `dataset_id` en `colstats/etl/sources.py` (instrucciones dentro del archivo)
> y corre `python -m colstats.etl.pipeline run <fuente_id>`, o deja que Airflow lo haga cada semana.
> Una fuente real **reemplaza** los datos demo de su indicador (no se mezclan), `seed-demo` nunca pisa cifras
> reales y `python -m colstats.etl.pipeline clear-demo` borra todo lo sintético.
> Si el código DIVIPOLA del dataset es numérico, agrega `"divipola_tipo": "numero"` a la fuente.

PostgreSQL queda publicado solo en `127.0.0.1:5432`. Cambia `POSTGRES_PASSWORD` en `.env` si compartes el equipo.
Los metadatos de Airflow viven en una base `airflow` (se crea con `docker/postgres-init/`; si ya tenías el
volumen `pgdata` de antes, créala con `docker compose exec db psql -U colstats -c "CREATE DATABASE airflow"`).

## Sin Docker (desarrollo)

```bash
python -m venv .venv && source .venv/bin/activate      # en Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt   # incluye pytest
python -m colstats.etl.pipeline seed-demo               # usa SQLite (colstats.db) por defecto
python -m flask --app colstats.web run
pytest
```

Para PostgreSQL local define `DATABASE_URL` y `DB_SCHEMA=core` (ver `.env.example`).

## Endpoints

| Endpoint | Qué devuelve |
| --- | --- |
| `GET /api/v1/indicadores` | Catálogo de indicadores |
| `GET /api/v1/territorios?nivel=municipio` | Territorios con código DIVIPOLA |
| `GET /api/v1/anios` | Años con datos |
| `GET /api/v1/ranking?indicador=&anio=&limit=&offset=` | Municipios ordenados por valor (`limit` 1–500, `offset` ≥ 0) |
| `GET /api/v1/indicadores/{id}/serie?divipola=` | Serie histórica + promedio del Meta |
| `GET /api/v1/comparar?indicador=&divipola=50001,50006` | Varios municipios lado a lado (máx. 10) |
| `GET /api/v1/municipios/{divipola}?anio=` | Perfil: percentiles, posición y municipios similares. Sin `anio`, cada indicador usa su año más reciente |
| `GET /api/v1/estado` | Fuentes, última corrida global y por fuente, fuentes con error |
| `GET /health` | `ok`, `degradado` (200: la última corrida de alguna fuente falló) o 503 si la base no responde |

## Estructura

```
colstats/
  models.py, db.py, config.py   modelo de datos (SQLAlchemy Core) y conexión
  etl/                          extract, transform, load, demo, pipeline (CLI)
  web/                          app Flask: routes, services, templates, static
airflow/dags/                   un DAG por fuente (extract → transform → load → validate)
tests/                          pytest para ETL y API
```

El upsert (`ON CONFLICT DO UPDATE`) hace que recargar una fuente no duplique filas.
Los datos se validan **antes** de cargarse; si fallan, `fact_indicador` no se toca y el run queda en `error`.
Tras cada corrida exitosa se podan `raw_carga` y `stg_indicador`, conservando las últimas `RETENER_CORRIDAS` (3) por fuente.
