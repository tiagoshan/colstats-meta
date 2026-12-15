import pytest

from colstats.db import get_engine, init_db
from colstats.etl.demo import cargar_demo
from colstats.web import create_app


@pytest.fixture()
def engine(tmp_path):
    eng = get_engine(f"sqlite:///{tmp_path / 'test.db'}")
    init_db(eng)
    cargar_demo(eng)
    return eng


@pytest.fixture()
def client(tmp_path, engine):
    app = create_app({"DATABASE_URL": f"sqlite:///{tmp_path / 'test.db'}", "TESTING": True})
    return app.test_client()
