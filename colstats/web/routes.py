from flask import Blueprint, current_app, jsonify, render_template, request

from . import services

api = Blueprint("api", __name__, url_prefix="/api/v1")
paginas = Blueprint("paginas", __name__)

LIMIT_MAX = 500
COMPARAR_MAX = 10


def _conn():
    return current_app.extensions["engine"].connect()


def _error(codigo: int, mensaje: str):
    return jsonify({"error": mensaje}), codigo


def _anio_param(conn, indicador_id: str | None = None, por_defecto: bool = True):
    """Lee ?anio=. Sin él: el año más reciente del indicador (o None si por_defecto=False)."""
    valor = request.args.get("anio")
    if valor is None:
        return (services.anio_mas_reciente(conn, indicador_id) if por_defecto else None), None
    try:
        return int(valor), None
    except ValueError:
        return None, _error(400, "El parámetro 'anio' debe ser un entero.")


@paginas.get("/")
def inicio():
    return render_template("index.html")


@api.get("/indicadores")
def indicadores():
    with _conn() as conn:
        return jsonify(services.listar_indicadores(conn))


@api.get("/territorios")
def territorios():
    with _conn() as conn:
        return jsonify(services.listar_territorios(conn, request.args.get("nivel")))


@api.get("/anios")
def anios():
    with _conn() as conn:
        return jsonify(services.listar_anios(conn))


@api.get("/indicadores/<indicador_id>/serie")
def serie(indicador_id):
    divipola = request.args.get("divipola")
    if not divipola:
        return _error(400, "Falta el parámetro 'divipola'.")
    with _conn() as conn:
        if not services.obtener_indicador(conn, indicador_id):
            return _error(404, f"Indicador '{indicador_id}' no existe.")
        if not services.obtener_territorio(conn, divipola):
            return _error(404, f"Territorio '{divipola}' no existe.")
        return jsonify(services.serie(conn, indicador_id, divipola))


@api.get("/ranking")
def ranking():
    indicador_id = request.args.get("indicador")
    if not indicador_id:
        return _error(400, "Falta el parámetro 'indicador'.")
    try:
        limit = int(request.args.get("limit", 100))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        return _error(400, "'limit' y 'offset' deben ser enteros.")
    if limit < 1 or offset < 0:
        return _error(400, "'limit' debe ser al menos 1 y 'offset' no puede ser negativo.")
    limit = min(limit, LIMIT_MAX)
    with _conn() as conn:
        if not services.obtener_indicador(conn, indicador_id):
            return _error(404, f"Indicador '{indicador_id}' no existe.")
        anio, err = _anio_param(conn, indicador_id)
        if err:
            return err
        total, items = services.ranking(conn, indicador_id, anio, limit, offset)
    return jsonify({"indicador": indicador_id, "anio": anio, "total": total, "items": items})


@api.get("/comparar")
def comparar():
    indicador_id = request.args.get("indicador")
    codigos = list(dict.fromkeys(c for c in request.args.get("divipola", "").split(",") if c))
    if not indicador_id or not codigos:
        return _error(400, "Se requieren 'indicador' y 'divipola' (separados por coma).")
    if len(codigos) > COMPARAR_MAX:
        return _error(400, f"Se pueden comparar como máximo {COMPARAR_MAX} municipios a la vez.")
    with _conn() as conn:
        if not services.obtener_indicador(conn, indicador_id):
            return _error(404, f"Indicador '{indicador_id}' no existe.")
        return jsonify(services.comparar(conn, indicador_id, codigos))


@api.get("/municipios/<divipola>")
def municipio(divipola):
    """Sin ?anio=, cada indicador usa su año más reciente (campo 'anio' de cada indicador)."""
    with _conn() as conn:
        anio, err = _anio_param(conn, por_defecto=False)
        if err:
            return err
        perfil = services.perfil_municipio(conn, divipola, anio)
    if perfil is None:
        cuando = f" para el año {anio}" if anio is not None else ""
        return _error(404, f"No hay datos del municipio '{divipola}'{cuando}.")
    return jsonify(perfil)


@api.get("/grupos")
def grupos():
    """Agrupa los municipios por perfil. ?k= fija el número de grupos (2-6); sin él se elige solo."""
    k = None
    if request.args.get("k") is not None:
        try:
            k = int(request.args["k"])
        except ValueError:
            return _error(400, "El parámetro 'k' debe ser un entero.")
        if not services.K_MIN <= k <= services.K_MAX:
            return _error(400, f"'k' debe estar entre {services.K_MIN} y {services.K_MAX}.")
    with _conn() as conn:
        anio, err = _anio_param(conn, por_defecto=False)
        if err:
            return err
        resultado = services.agrupar_municipios(conn, k, anio)
    if resultado is None:
        return _error(404, "No hay suficientes municipios con datos para agrupar.")
    return jsonify(resultado)


@api.get("/estado")
def estado():
    with _conn() as conn:
        return jsonify(services.estado(conn))


@paginas.get("/health")
def health():
    """200 si la base responde. "degradado" (también 200, el servicio sigue sirviendo datos)
    si la última corrida de alguna fuente terminó en error; 503 si la base no responde."""
    try:
        with _conn() as conn:
            info = services.estado(conn)
    except Exception:  # la base no responde; el detalle va al log, no a la respuesta
        current_app.logger.exception("health: la base de datos no responde")
        return jsonify({"estado": "error", "detalle": "base de datos no disponible"}), 503
    con_error = info["fuentes_con_error"]
    return jsonify({
        "estado": "degradado" if con_error else "ok",
        "fuentes_con_error": con_error,
        "ultima_corrida": info["ultima_corrida"],
    })
