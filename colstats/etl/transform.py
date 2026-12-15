"""Transformación: limpia el JSON crudo y lo deja tipado en stg_indicador."""
import json

import pandas as pd
from sqlalchemy import delete, insert, select

from ..models import raw_carga, stg_indicador
from ..territorios import MUNICIPIOS_META


def limpiar_df(df: pd.DataFrame, columnas: dict) -> tuple[pd.DataFrame, int]:
    """Función pura (fácil de probar). Devuelve (filas limpias, número de filas rechazadas)."""
    total = len(df)
    if total == 0:
        return pd.DataFrame(columns=["divipola", "anio", "valor"]), 0

    faltan = [c for c in columnas.values() if c not in df.columns]
    if faltan:
        raise ValueError(f"Faltan columnas en la fuente: {faltan}")

    out = df[[columnas["divipola"], columnas["anio"], columnas["valor"]]].copy()
    out.columns = ["divipola", "anio", "valor"]

    out["divipola"] = (
        out["divipola"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(5)
    )
    out["anio"] = pd.to_numeric(out["anio"], errors="coerce")
    out["valor"] = pd.to_numeric(
        out["valor"].astype(str).str.replace(",", ".", regex=False), errors="coerce"
    )

    out = out.dropna(subset=["anio", "valor"])
    out = out[out["divipola"].isin(MUNICIPIOS_META)]
    out["anio"] = out["anio"].astype(int)
    out = out.drop_duplicates(subset=["divipola", "anio"], keep="last").reset_index(drop=True)
    return out, total - len(out)


def transformar(engine, source: dict, run_id: int) -> tuple[int, int]:
    """Lee raw_carga, limpia y escribe stg_indicador. Devuelve (filas limpias, rechazadas)."""
    with engine.connect() as conn:
        payload = conn.execute(
            select(raw_carga.c.payload).where(raw_carga.c.run_id == run_id)
        ).scalar_one()
    df = pd.DataFrame(json.loads(payload))
    limpio, rechazadas = limpiar_df(df, source["columnas"])

    registros = [
        {"run_id": run_id, "divipola": r.divipola, "anio": int(r.anio), "valor": float(r.valor)}
        for r in limpio.itertuples(index=False)
    ]
    with engine.begin() as conn:
        conn.execute(delete(stg_indicador).where(stg_indicador.c.run_id == run_id))
        if registros:
            conn.execute(insert(stg_indicador), registros)
    return len(registros), rechazadas
