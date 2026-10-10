import os
import sys
import tempfile

# app.py resolves DB_PATH and runs init_db() at import time, so the test DB
# location must be set before `import app` ever happens, or import would
# create/touch the real data/radiocalico.db file as a side effect.
_tmp_dir = tempfile.mkdtemp(prefix="radiocalico-test-")
os.environ["DB_PATH"] = os.path.join(_tmp_dir, "import-time.db")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as app_module  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "ratings.db"
    monkeypatch.setattr(app_module, "DB_PATH", str(db_file))
    app_module.init_db()
    app_module.app.testing = True
    with app_module.app.test_client() as test_client:
        yield test_client
