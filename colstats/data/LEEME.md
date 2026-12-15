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

## `dane_pobreza_meta.csv`

Incidencia de pobreza multidimensional (%) por municipio del Meta, años 2022 y 2024.
Columnas: `divipola, municipio, anio, pobreza_multidimensional`.

Origen: estimaciones municipales con modelo de áreas pequeñas (SAE) del DANE,
hojas `Multidimensional 2022` y `Multidimensional 2024` de
<https://sitios.dane.gov.co/EstimacionesModeloSAE/documentos/estimaciones-pobreza-alimentaria-fies-modelo-sae-2022-y-2024.xlsx>
(método: <https://sitios.dane.gov.co/EstimacionesModeloSAE/documentos/metodologia-estimaciones-pobreza-alimentaria-fies-modelo-sae-2022-y-2024.pdf>).

- Son **estimaciones de modelo**, no mediciones directas: las encuestas no dan cifras municipales confiables.
- Se excluyeron las estimaciones con coeficiente de variación > 0,3. En 2022 fueron 3: El Calvario (88 %),
  Puerto López (57 %) y San Juanito. Con 2024 no se excluyó ninguna.
- Algunos cambios entre 2022 y 2024 son grandes (p. ej. Mesetas de 13 % a 32 %); pueden deberse al modelo y no solo
  a un cambio real, así que conviene leerlos con cautela.

## `minsalud_contributivo_meta.csv`

Porcentaje de afiliados a salud que están en el régimen contributivo, por municipio del Meta, abril de 2022.
Columnas: `divipola, municipio, anio, afiliados_contributivo`.

Origen: "Número de afiliados por departamento, municipio y régimen", Ministerio de Salud y Protección Social
(<https://www.datos.gov.co/d/hn4i-593p>). El dataset trae las personas por régimen (`C` contributivo,
`S` subsidiado, `E` excepción); el valor es `C / (C + S + E) × 100`.

- Es una **aproximación a la formalidad laboral**, no una tasa de desempleo (el DANE no publica desempleo
  municipal). Reemplazó al indicador `tasa_desempleo`.
- El dataset solo tiene **un corte** (abril de 2022), así que el indicador no tiene evolución en el tiempo.
