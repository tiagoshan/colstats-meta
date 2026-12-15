from datetime import datetime, timezone

from sqlalchemy import create_engine, text

from .config import DATABASE_URL, DB_SCHEMA
from .models import metadata

_engine = None


def ahora() -> datetime:
    """Hora UTC sin zona horaria (como se guarda en la base)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_engine(url: str | None = None):
    global _engine
    if url:
        return create_engine(url, future=True)
    if _engine is None:
        _engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
    return _engine


def init_db(engine=None) -> None:
    """Crea el esquema (solo PostgreSQL) y las tablas si no existen."""
    engine = engine or get_engine()
    if DB_SCHEMA and engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{DB_SCHEMA}"'))
    metadata.create_all(engine)
