"""Never run the integration suite with the application's database defaults."""
import os
import tempfile
from pathlib import Path

if os.getenv("APP_ENV") != "test" or not os.getenv("POSTGRES_DB", "").endswith("_test"):
    raise RuntimeError("Use APP_ENV=test and an isolated POSTGRES_DB ending in _test.")

_storage = tempfile.TemporaryDirectory(prefix="td_test_")
os.environ["TRUSTDESK_STORAGE_ROOT"] = str(Path(_storage.name).resolve())

# Each test owns its request quota. Preserve the production middleware and
# exercise the actual limit separately in the rate-limit regression test.
import pytest


@pytest.fixture(autouse=True)
def fresh_quota():
    from app.main import app
    from app.core.request_controls import RequestControls
    layer = app.middleware_stack
    while layer is not None:
        if isinstance(layer, RequestControls):
            layer.clients.clear()
        layer = getattr(layer, "app", None)
