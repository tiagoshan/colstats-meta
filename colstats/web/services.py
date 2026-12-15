"""Consultas de solo lectura que alimentan la API. Sin lógica HTTP aquí."""
from collections import defaultdict

import numpy as np
import pandas as pd
from sqlalchemy import and_, func, select

from .. import config
from ..models import (
    dim_fuente, dim_indicador, dim_territorio, etl_run_log, fact_indicador,
)

T, I, FA = dim_territorio, dim_indicador, fact_indicador
SIMILARES = 5


def _filas(conn, stmt) -> list[dict]:
    return [dict(r) for r in conn.execute(stmt).mappings().all()]


def listar_indicadores(conn) -> list[dict]:
    return _filas(conn, select(I).order_by(I.c.categoria, I.c.nombre))


def listar_territorios(conn, nivel: str | None = None) -> list[dict]:
    stmt = select(T).order_by(T.c.nombre)
    if nivel:
        stmt = stmt.where(T.c.nivel == nivel)
    return _filas(conn, stmt)


def listar_anios(conn) -> list[int]:
    filas = conn.execute(select(FA.c.anio).distinct().order_by(FA.c.anio.desc())).all()
    return [f[0] for f in filas]


def obtener_indicador(conn, indicador_id: str) -> dict | None:
    fila = conn.execute(select(I).where(I.c.indicador_id == indicador_id)).mappings().first()
    return dict(fila) if fila else None


def obtener_territorio(conn, divipola: str) -> dict | None:
    fila = conn.execute(select(T).where(T.c.divipola == divipola)).mappings().first()
    return dict(fila) if fila else None


def anio_mas_reciente(conn, indicador_id: str | None = None) -> int | None:
    stmt = select(func.max(FA.c.anio))
    if indicador_id:
        stmt = stmt.where(FA.c.indicador_id == indicador_id)
    return conn.execute(stmt).scalar()


def ranking(conn, indicador_id: str, anio: int, limit: int = 100, offset: int = 0) -> tuple[int, list[dict]]:
    """Municipios de mayor a menor valor, con su posición. La paginación se hace en SQL.
    Devuelve (total de municipios con dato, filas de la página)."""
    base = (
        select(
            T.c.divipola, T.c.nombre, FA.c.valor,
            func.row_number().over(order_by=(FA.c.valor.desc(), T.c.nombre)).label("posicion"),
        )
        .join(FA, FA.c.divipola == T.c.divipola)
        .where(FA.c.indicador_id == indicador_id, FA.c.anio == anio, T.c.nivel == "municipio")
    ).subquery()
    total = conn.execute(select(func.count()).select_from(base)).scalar_one()
    items = _filas(conn, select(base).order_by(base.c.posicion).limit(limit).offset(offset))
    return total, items


def _promedio_meta(conn, indicador_id: str) -> list[dict]:
    promedio = _filas(conn, (
        select(FA.c.anio, func.avg(FA.c.valor).label("valor"))
        .join(T, T.c.divipola == FA.c.divipola)
        .where(FA.c.indicador_id == indicador_id, T.c.nivel == "municipio")
        .group_by(FA.c.anio).order_by(FA.c.anio)
    ))
    for p in promedio:
        p["valor"] = round(float(p["valor"]), 2)
    return promedio


def serie(conn, indicador_id: str, divipola: str) -> dict:
    propia = _filas(conn, (
        select(FA.c.anio, FA.c.valor)
        .where(FA.c.indicador_id == indicador_id, FA.c.divipola == divipola)
        .order_by(FA.c.anio)
    ))
    return {"serie": propia, "promedio_meta": _promedio_meta(conn, indicador_id)}


def comparar(conn, indicador_id: str, divipolas: list[str]) -> list[dict]:
    """Series de varios municipios con un número fijo de consultas (no una por municipio)."""
    codigos = list(dict.fromkeys(divipolas))  # sin repetidos, conserva el orden
    nombres = {t["divipola"]: t["nombre"]
               for t in _filas(conn, select(T).where(T.c.divipola.in_(codigos)))}
    por_codigo: dict[str, list[dict]] = defaultdict(list)
    for f in _filas(conn, (
        select(FA.c.divipola, FA.c.anio, FA.c.valor)
        .where(FA.c.indicador_id == indicador_id, FA.c.divipola.in_(codigos))
        .order_by(FA.c.anio)
    )):
        por_codigo[f["divipola"]].append({"anio": f["anio"], "valor": f["valor"]})
    promedio = _promedio_meta(conn, indicador_id)
    return [
        {"divipola": c, "nombre": nombres[c], "serie": por_codigo.get(c, []), "promedio_meta": promedio}
        for c in codigos if c in nombres
    ]


def _anios_por_indicador(conn) -> dict[str, int]:
    filas = conn.execute(select(FA.c.indicador_id, func.max(FA.c.anio)).group_by(FA.c.indicador_id)).all()
    return {f[0]: f[1] for f in filas}


def _pivot(conn, anio: int | None) -> pd.DataFrame:
    """Matriz municipio x indicador. Con anio=None cada indicador usa su propio año más reciente
    (así las proyecciones de un indicador no dejan vacíos a los demás)."""
    stmt = (
        select(FA.c.divipola, FA.c.indicador_id, FA.c.valor)
        .join(T, T.c.divipola == FA.c.divipola)
        .where(T.c.nivel == "municipio")
    )
    if anio is None:
        ultimo = (
            select(FA.c.indicador_id, func.max(FA.c.anio).label("anio"))
            .group_by(FA.c.indicador_id).subquery()
        )
        stmt = stmt.join(ultimo, and_(FA.c.indicador_id == ultimo.c.indicador_id,
                                      FA.c.anio == ultimo.c.anio))
    else:
        stmt = stmt.where(FA.c.anio == anio)
    filas = _filas(conn, stmt)
    if not filas:
        return pd.DataFrame()
    return pd.DataFrame(filas).pivot(index="divipola", columns="indicador_id", values="valor")


def _estandarizar(pivot: pd.DataFrame) -> pd.DataFrame:
    """Puntajes z por indicador (población en escala logarítmica: es muy asimétrica).
    Los vacíos valen 0, es decir, el promedio del Meta."""
    X = pivot.copy()
    if "poblacion" in X:
        X["poblacion"] = np.log1p(X["poblacion"])
    std = X.std(ddof=0).replace(0, 1)
    return ((X - X.mean()) / std).fillna(0.0)


def _similares(pivot: pd.DataFrame, divipola: str, nombres: dict, n: int = SIMILARES) -> list[dict]:
    Z = _estandarizar(pivot)
    distancias = np.linalg.norm(Z.values - Z.loc[divipola].values, axis=1)
    dist = pd.Series(distancias, index=Z.index).drop(divipola)
    if dist.empty:  # único municipio con datos: no hay con quién compararlo
        return []
    maxima = float(dist.max())
    if not maxima > 0:  # todos idénticos (o NaN): evita dividir por cero
        maxima = 1.0
    orden = dist.sort_values().head(n)
    return [{
        "divipola": cod,
        "nombre": nombres.get(cod, cod),
        # 100 = idéntico; 0 = el municipio más distinto del Meta
        "similitud": round(float(100 * (1 - d / maxima)), 1),
        "valores": {k: (None if pd.isna(v) else float(v)) for k, v in pivot.loc[cod].items()},
    } for cod, d in orden.items()]


# ---------- Agrupación de municipios (clustering) ----------
K_MIN, K_MAX = 2, 6
RASGO_Z = 0.5  # |z| del centroide desde el cual un indicador define el grupo


def _kmeans(Z: np.ndarray, k: int, n_init: int = 25, seed: int = 0) -> tuple[np.ndarray, float]:
    """K-means con inicialización k-means++ y varios reinicios. Determinista (semilla fija).
    Devuelve (etiquetas, inercia) del mejor reinicio."""
    rng = np.random.default_rng(seed)
    n = len(Z)
    mejor_et, mejor_in = None, np.inf
    for _ in range(n_init):
        centros = [Z[rng.integers(n)]]
        while len(centros) < k:
            d2 = np.min([((Z - c) ** 2).sum(axis=1) for c in centros], axis=0)
            total = d2.sum()
            idx = rng.integers(n) if total <= 0 else rng.choice(n, p=d2 / total)
            centros.append(Z[idx])
        centros = np.array(centros)
        et = None
        for _ in range(100):
            d = ((Z[:, None, :] - centros[None, :, :]) ** 2).sum(axis=2)
            nuevo = d.argmin(axis=1)
            if et is not None and np.array_equal(nuevo, et):
                break
            et = nuevo
            for j in range(k):
                miembros = Z[et == j]
                if len(miembros):
                    centros[j] = miembros.mean(axis=0)
                else:  # grupo vacío: se reinicia en el punto peor representado
                    centros[j] = Z[d.min(axis=1).argmax()]
        inercia = float(((Z - centros[et]) ** 2).sum())
        if inercia < mejor_in - 1e-12:
            mejor_et, mejor_in = et.copy(), inercia
    return mejor_et, mejor_in


def _silueta(Z: np.ndarray, et: np.ndarray) -> float:
    """Silueta media (1 = grupos compactos y bien separados; 0 = sin estructura clara)."""
    D = np.linalg.norm(Z[:, None, :] - Z[None, :, :], axis=2)
    grupos = np.unique(et)
    valores = []
    for i in range(len(Z)):
        propio = et == et[i]
        if propio.sum() <= 1:
            valores.append(0.0)
            continue
        a = D[i, propio].sum() / (propio.sum() - 1)
        b = min(D[i, et == g].mean() for g in grupos if g != et[i])
        valores.append((b - a) / max(a, b) if max(a, b) > 0 else 0.0)
    return float(np.mean(valores))


def agrupar_municipios(conn, k: int | None = None, anio: int | None = None) -> dict | None:
    """Agrupa los municipios por perfil de indicadores (k-means sobre puntajes z).
    Sin k se elige el que maximiza la silueta entre K_MIN y K_MAX. Es descriptivo, no predictivo."""
    pivot = _pivot(conn, anio)
    pivot = pivot.loc[:, pivot.notna().any()] if not pivot.empty else pivot
    n = len(pivot)
    if n < 4:  # con tan pocos municipios agrupar no aporta nada
        return None
    Z = _estandarizar(pivot)
    X = Z.values
    tope = min(K_MAX, n - 1)

    if k is None:
        candidatos = {kk: _kmeans(X, kk) for kk in range(K_MIN, tope + 1)}
        k = max(candidatos, key=lambda kk: _silueta(X, candidatos[kk][0]))
    else:
        k = max(K_MIN, min(k, tope))
        candidatos = {k: _kmeans(X, k)}
    etiquetas = candidatos[k][0]
    silueta = _silueta(X, etiquetas)

    nombres = {t["divipola"]: t["nombre"] for t in listar_territorios(conn, "municipio")}
    catalogo = {i["indicador_id"]: i for i in listar_indicadores(conn)}
    # Orden estable: grupos de mayor a menor tamaño; el empate lo resuelve el primer código.
    ids = sorted(set(etiquetas), key=lambda g: (-int((etiquetas == g).sum()), min(Z.index[etiquetas == g])))
    grupos = []
    for pos, g in enumerate(ids):
        mask = etiquetas == g
        centro = Z[mask].mean()
        rasgos = [
            {"indicador_id": ind, "nombre": catalogo.get(ind, {}).get("nombre", ind),
             "direccion": "alto" if z > 0 else "bajo", "z": round(float(z), 2)}
            for ind, z in sorted(centro.items(), key=lambda kv: -abs(kv[1])) if abs(z) >= RASGO_Z
        ]
        promedios = {ind: (None if pd.isna(v) else round(float(v), 2)) for ind, v in pivot[mask].mean().items()}
        grupos.append({
            "id": pos + 1,
            "etiqueta": chr(ord("A") + pos),
            "tamano": int(mask.sum()),
            "rasgos": rasgos,
            "promedios": promedios,
            "municipios": [
                {"divipola": c, "nombre": nombres.get(c, c)}
                for c in sorted(Z.index[mask], key=lambda c: nombres.get(c, c))
            ],
        })
    return {
        "k": int(k),
        "silueta": round(silueta, 3),
        "n_municipios": n,
        "indicadores": [i for i in Z.columns],
        "grupos": grupos,
        "nota": "Agrupación exploratoria (k-means sobre puntajes z, población en escala logarítmica). "
                "Describe parecidos entre municipios; no predice ni explica causas.",
    }


def perfil_municipio(conn, divipola: str, anio: int | None = None) -> dict | None:
    """Perfil de un municipio. Con anio=None cada indicador usa su año más reciente
    (se informa en el campo "anio" de cada indicador)."""
    terr = obtener_territorio(conn, divipola)
    if not terr or terr["nivel"] != "municipio":
        return None
    pivot = _pivot(conn, anio)
    if divipola not in pivot.index:
        return None

    anios_ind = _anios_por_indicador(conn) if anio is None else {}
    catalogo = {i["indicador_id"]: i for i in listar_indicadores(conn)}
    indicadores = []
    for ind_id, info in catalogo.items():
        if ind_id not in pivot:
            continue
        col = pivot[ind_id]
        valor = col.get(divipola)
        if pd.isna(valor):
            continue
        n = int(col.notna().sum())
        posicion = int(col.rank(ascending=False, method="min")[divipola])
        percentil = round((n - posicion) / (n - 1) * 100, 1) if n > 1 else 100.0
        indicadores.append({
            "indicador_id": ind_id, "nombre": info["nombre"], "categoria": info["categoria"],
            "unidad": info["unidad"], "descripcion": info["descripcion"], "mayor_es_mejor": info["mayor_es_mejor"],
            "anio": anio if anio is not None else anios_ind.get(ind_id),
            "valor": float(valor), "promedio_meta": round(float(col.mean()), 2),
            "posicion": posicion, "total": n, "percentil": percentil,
        })
    if not indicadores:
        return None

    nombres = {t["divipola"]: t["nombre"] for t in listar_territorios(conn, "municipio")}
    return {
        "territorio": terr,
        "anio": anio if anio is not None else max(i["anio"] for i in indicadores),
        "indicadores": indicadores,
        "similares": _similares(pivot, divipola, nombres),
    }


def _iso(fila: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in fila.items()}


def estado(conn) -> dict:
    fuentes = [_iso(f) for f in _filas(conn, select(dim_fuente).order_by(dim_fuente.c.fuente_id))]
    ultima = conn.execute(
        select(etl_run_log).order_by(etl_run_log.c.run_id.desc()).limit(1)
    ).mappings().first()
    # Última corrida de cada fuente (la global puede ser de otra fuente y ocultar un error).
    ultimos_ids = select(func.max(etl_run_log.c.run_id)).group_by(etl_run_log.c.fuente_id)
    por_fuente = [_iso(r) for r in _filas(conn, (
        select(etl_run_log).where(etl_run_log.c.run_id.in_(ultimos_ids)).order_by(etl_run_log.c.fuente_id)
    ))]
    # "demo" = hay cifras sintéticas realmente en uso, no solo una fuente registrada.
    # Indicadores cuyas cifras son sintéticas (puede haber unos reales y otros no).
    indicadores_demo = sorted(r[0] for r in conn.execute(
        select(FA.c.indicador_id).join(dim_fuente, dim_fuente.c.fuente_id == FA.c.fuente_id)
        .where(dim_fuente.c.es_demo.is_(True)).distinct()
    ))
    return {
        "departamento": config.DEPARTAMENTO_NOMBRE,
        "demo": bool(indicadores_demo),
        "indicadores_demo": indicadores_demo,
        "fuentes": fuentes,
        "ultima_corrida": _iso(dict(ultima)) if ultima else None,
        "ultimas_corridas": por_fuente,
        "fuentes_con_error": [r["fuente_id"] for r in por_fuente if r["estado"] == "error"],
    }
