# Datos locales

Fuentes que no están en la API de datos.gov.co. Se leen con `"archivo"` en `colstats/etl/sources.py`.

## `dane_poblacion_meta.csv`

Población total (cabecera + centros poblados y rural disperso) de los 29 municipios del Meta, 2011–2024.
Columnas: `divipola, municipio, anio, poblacion`.

Origen: proyecciones de población municipal del DANE
(<https://www.dane.gov.co/estadisticas-por-tema/demografia-y-poblacion/proyecciones-de-poblacion>):
- 2011–2017: `DCD-area-proypoblacion-Mun-2005-2017_VP.xlsx`
- 2018–2024: `PPED-AreaMun-2018-2042_VP.xlsx` (actualización post-COVID, base Censo 2018)

Se tomó la fila `Total` de cada municipio. Las dos series vienen de actualizaciones distintas del DANE,
así que puede haber un pequeño salto entre 2017 y 2018.

Para actualizarlo, descarga los Excel de la misma página y vuelve a generar el CSV con ese filtro.
