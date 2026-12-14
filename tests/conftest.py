import sys
from datetime import date, datetime, time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from app.demo import seed_demo  # noqa: E402

TODAY = date.today()
NOW = datetime.combine(TODAY, time(11, 0))


@pytest.fixture()
def app(tmp_path):
    app = create_app(
        {"DATABASE": str(tmp_path / "test.sqlite"), "TESTING": True, "TODAY": TODAY, "NOW": NOW}
    )
    with app.app_context():
        from app import get_db

        seed_demo(get_db(), as_of=TODAY)
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    with app.app_context():
        from app import get_db

        yield get_db()
