from flask import Flask

from ..db import get_engine
from .routes import api, paginas


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(config or {})
    app.json.ensure_ascii = False
    app.json.sort_keys = False
    app.extensions["engine"] = get_engine(app.config.get("DATABASE_URL"))
    app.register_blueprint(paginas)
    app.register_blueprint(api)
    return app
