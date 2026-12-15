"""Configuración central. Todo lo sensible viene de variables de entorno."""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///colstats.db")
# En PostgreSQL se usa el esquema "core"; en SQLite (pruebas) no hay esquemas.
DB_SCHEMA = os.environ.get("DB_SCHEMA") or None

DEPARTAMENTO_COD = "50"
DEPARTAMENTO_NOMBRE = "Meta"

SOCRATA_BASE_URL = os.environ.get("SOCRATA_BASE_URL", "https://www.datos.gov.co")
SOCRATA_APP_TOKEN = os.environ.get("SOCRATA_APP_TOKEN")

# Cuántas corridas recientes por fuente conservan sus tablas raw_carga y stg_indicador.
RETENER_CORRIDAS = max(1, int(os.environ.get("RETENER_CORRIDAS", "3")))
