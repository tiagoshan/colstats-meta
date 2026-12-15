"""Catálogo de indicadores. Se carga a dim_indicador."""

INDICADORES = {
    "poblacion": {
        "nombre": "Población total",
        "categoria": "Demografía",
        "unidad": "personas",
        "descripcion": "Población total proyectada del municipio.",
        "mayor_es_mejor": None,
        "rango_min": 0,
        "rango_max": 5_000_000,
    },
    "cobertura_neta": {
        "nombre": "Cobertura neta en educación",
        "categoria": "Educación",
        "unidad": "%",
        "descripcion": "Porcentaje de la población en edad escolar matriculada en el nivel que le corresponde. "
                       "Puede superar 100 % en algunos municipios: el MEN la calcula con matrícula frente a "
                       "proyecciones de población, y ambas cifras no siempre coinciden.",
        "mayor_es_mejor": True,
        "rango_min": 0,
        "rango_max": 200,  # el MEN publica valores de hasta ~168 % en el Meta; se conservan tal cual
    },
    "pobreza_multidimensional": {
        "nombre": "Pobreza multidimensional",
        "categoria": "Pobreza",
        "unidad": "%",
        "descripcion": "Porcentaje de hogares con privaciones en varias dimensiones de bienestar. Estimación de modelo (áreas pequeñas) del DANE, no una medición directa.",
        "mayor_es_mejor": False,
        "rango_min": 0,
        "rango_max": 100,
    },
    "tasa_desempleo": {
        "nombre": "Tasa de desempleo",
        "categoria": "Empleo",
        "unidad": "%",
        "descripcion": "Porcentaje de la fuerza laboral que busca empleo y no lo encuentra.",
        "mayor_es_mejor": False,
        "rango_min": 0,
        "rango_max": 100,
    },
}
