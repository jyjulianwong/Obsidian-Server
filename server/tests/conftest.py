import os

# auth.py reads its configuration at import time, so this must run before any
# application module is imported.
os.environ.setdefault("OBSIDIAN_SIGNING_KEY_SSM_PARAM", "/test/jwt_signing_key")
os.environ.setdefault("OBSIDIAN_ISSUER", "https://auth.test")
os.environ.setdefault("OBSIDIAN_JWKS_URI", "https://jwks.test/.well-known/jwks.json")
os.environ.setdefault("OBSIDIAN_ALLOWED_AUDIENCES", "service-a,service-b")
os.environ["AWS_DEFAULT_REGION"] = "eu-west-2"

import pytest  # noqa: E402
from authlib.jose import JsonWebKey  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import devices  # noqa: E402
import main  # noqa: E402


@pytest.fixture(scope="session")
def signing_key():
    return JsonWebKey.generate_key("RSA", 2048, is_private=True)


@pytest.fixture(autouse=True)
def _patch_signing_key(monkeypatch, signing_key):
    monkeypatch.setattr(auth, "_signing_key", lambda: signing_key)


@pytest.fixture
def active_devices(monkeypatch):
    """Mutable set of device ids the fake devices table treats as active."""
    active: set[str] = {"laptop"}
    monkeypatch.setattr(devices, "is_device_active", lambda device_id: device_id in active)
    return active


@pytest.fixture
def client(monkeypatch):
    # Dev mode lets tests simulate a verified mTLS device via a header.
    import mtls

    monkeypatch.setattr(mtls, "_DEV_MODE", True)
    return TestClient(main.app)
