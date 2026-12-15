# ColStats Meta

Explorador de indicadores socioeconómicos de los 29 municipios del Meta (Colombia).
Pipeline de datos abiertos (datos.gov.co / DANE) → PostgreSQL → API Flask → dashboard web con tema claro y oscuro.

![Perfil de Villavicencio en modo claro](docs/captura-claro.jpg)

> **Estado:** versión temprana. El flujo funciona de punta a punta y los **cuatro indicadores tienen datos reales**:
> cobertura neta en educación (MEN), población y pobreza multidimensional (DANE) y afiliados al régimen contributivo
> (Ministerio de Salud). `seed-demo` solo sirve para probar sin conexión.

```
datos.gov.co  →  Airflow (semanal)  →  PostgreSQL (raw / staging / core)  →  Flask API  →  Dashboard
              extract → transform → validate → load
```

## Qué se puede hacer

- **Perfil por municipio** (Lámina 01): posición en el Meta, valores de cada indicador y percentil de cada uno frente a los 29 municipios.
- **Comparación con el promedio** (Lámina 02) y **evolución en el tiempo** (Lámina 03) del indicador elegido.
- **Municipios similares** (Lámina 04): los 5 más cercanos según el conjunto de indicadores.
- **Grupo de perfil** (Lámina 05): agrupación de municipios con perfiles parecidos (clustering k-means).
- **Modo claro u oscuro**, con selector. Recuerda tu elección y, la primera vez, usa la preferencia de tu sistema.
- **Animaciones** de entrada y de scroll hechas con CSS y JavaScript, sin librerías. Se desactivan si el sistema pide reducir movimiento.

![Perfil en modo oscuro](docs/captura-oscuro.jpg)

### Agrupación de municipios

K-means sobre los indicadores estandarizados (puntajes z, con la población en escala logarítmica), implementado con numpy y sin
dependencias extra. Es determinista: la misma base siempre da la misma agrupación. Sin `?k=`, el número de grupos (2 a 6) se elige
con el coeficiente de silueta. Cada grupo se describe por los indicadores que lo distinguen del promedio del Meta.

![Grupo de perfil](docs/captura-grupos.jpg)

Es una herramienta **descriptiva**: muestra parecidos entre municipios, no predice ni explica causas. Con los datos demo la
separación entre grupos es débil (silueta ≈ 0,25) y la tarjeta lo indica; con datos reales y más indicadores será más informativa.

## Fuentes de datos

| Indicador | Estado | Fuente |
| --- | --- | --- |
| Cobertura neta en educación | **Real** (2011–2024) | MEN, dataset [`nudc-7mev`](https://www.datos.gov.co/d/nudc-7mev) en datos.gov.co |
| Población total | **Real** (2011–2024) | DANE, [proyecciones municipales](https://www.dane.gov.co/estadisticas-por-tema/demografia-y-poblacion/proyecciones-de-poblacion), leídas de un CSV local (`colstats/data/`) |
| Afiliados al régimen contributivo | **Real** (solo abril de 2022) | Ministerio de Salud, dataset [`hn4i-593p`](https://www.datos.gov.co/d/hn4i-593p). Aproxima la formalidad laboral; **no es desempleo**: el DANE no lo publica por municipio |
| Pobreza multidimensional | **Real** (2022 y 2024) | DANE, [estimaciones municipales con modelo de áreas pequeñas](https://sitios.dane.gov.co/EstimacionesModeloSAE/), leídas de un CSV local |

Para traer los datos reales: `python -m colstats.etl.pipeline run men_cobertura` y `python -m colstats.etl.pipeline run dane_poblacion` y `python -m colstats.etl.pipeline run dane_pobreza` y `python -m colstats.etl.pipeline run minsalud_contributivo`.

La población 2011–2017 y la de 2018–2024 vienen de dos actualizaciones distintas del DANE, así que puede haber un
pequeño salto entre 2017 y 2018 (detalle en `colstats/data/LEEME.md`).

La pobreza multidimensional son **estimaciones de modelo**, no mediciones directas, y solo hay dos años. Se
excluyeron 3 estimaciones de 2022 por poco confiables (El Calvario, Puerto López y San Juanito).

Notas sobre la cobertura neta: el MEN la publica con valores **superiores a 100 %** en varios municipios (hasta ~168 %),
porque compara matrícula con proyecciones de población que no siempre coinciden. Se conservan tal cual y el rango de
validación llega a 200. Además, el dataset trae los códigos de otros departamentos sin cero a la izquierda (Antioquia
`5001`), por eso el filtro del Meta exige códigos de 5 dígitos. Los valores vacíos de la fuente se descartan.

## Arranque rápido (con Docker)

```bash
cp .env.example .env
docker compose up -d --build
for f in men_cobertura dane_poblacion dane_pobreza minsalud_contributivo; do
  docker compose exec api python -m colstats.etl.pipeline run $f   # datos reales
done
```

- Dashboard y API: http://localhost:8000
- Airflow: http://localhost:8080  (usuario `admin`; la contraseña sale en `docker compose logs airflow`)

> Las cuatro fuentes cargan datos **reales**. Para probar sin conexión, `python -m colstats.etl.pipeline seed-demo`
> genera datos **sintéticos** (la interfaz lo avisa con un banner). Una fuente real **reemplaza** los datos demo de su
> indicador (no se mezclan), `seed-demo` nunca pisa cifras reales y `python -m colstats.etl.pipeline clear-demo`
> borra todo lo sintético. Airflow puede correr las fuentes cada semana.
> Para añadir una fuente nueva, agrégala en `colstats/etl/sources.py` (instrucciones dentro del archivo). Si el código
> DIVIPOLA del dataset es numérico, agrega `"divipola_tipo": "numero"`.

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
| `GET /api/v1/grupos?k=&anio=` | Municipios agrupados por perfil: grupos, rasgos distintivos y silueta. `k` entre 2 y 6 (opcional) |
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
docs/                           capturas usadas en este README
```

El upsert (`ON CONFLICT DO UPDATE`) hace que recargar una fuente no duplique filas.
Los datos se validan **antes** de cargarse; si fallan, `fact_indicador` no se toca y el run queda en `error`.
Tras cada corrida exitosa se podan `raw_carga` y `stg_indicador`, conservando las últimas `RETENER_CORRIDAS` (3) por fuente.

## Pendiente

- **Desempleo municipal:** no existe una cifra oficial por municipio, así que no hay ese indicador. Si aparece una fuente, se puede añadir.
- **Afiliados al régimen contributivo:** solo tiene un corte (abril de 2022), por lo que no muestra evolución.
- **Pobreza multidimensional:** son estimaciones de modelo para 2022 y 2024; los cambios entre ambos años pueden ser ruido del modelo.
- **Posición y percentil:** el ranking pone la posición 1 al valor más alto, sin distinguir si más es mejor o peor (por ejemplo, en pobreza).
- Probar el pipeline de forma programada (Airflow) y desplegarlo.
- Revisar la interfaz en pantallas pequeñas (hoy solo se ha probado en escritorio).

## Licencia

© 2026 tiagoshan. Todos los derechos reservados. El código no puede reutilizarse, modificarse ni redistribuirse sin autorización. Los datos pertenecen a sus fuentes (DANE, MEN y Ministerio de Salud) y se rigen por sus propias condiciones de uso.
