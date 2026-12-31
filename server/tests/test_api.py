import logging

from authlib.jose import jwt


def _post_token(client, device="laptop", **params):
    headers = {"x-dev-device-id": device} if device else {}
    return client.post("/auth/token", headers=headers, params=params)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_issues_token_for_requested_audience(client, active_devices, signing_key):
    response = _post_token(client, audience="service-b")

    assert response.status_code == 200
    claims = jwt.decode(response.json()["access_token"], signing_key)
    assert claims["aud"] == "service-b"
    assert claims["sub"] == "laptop"


def test_missing_audience_is_400(client, active_devices):
    assert _post_token(client).status_code == 400


def test_unknown_audience_is_400(client, active_devices):
    response = _post_token(client, audience="service-evil")
    assert response.status_code == 400


def test_no_client_certificate_is_401(client, active_devices):
    assert _post_token(client, device=None, audience="service-a").status_code == 401


def test_revoked_device_is_403_and_logged(client, active_devices, caplog):
    active_devices.clear()

    with caplog.at_level(logging.WARNING, logger="obsidian"):
        response = _post_token(client, device="laptop", audience="service-a")

    assert response.status_code == 403
    assert "device_denied device_id=laptop" in caplog.text


def test_unknown_device_is_403(client, active_devices):
    assert _post_token(client, device="stranger", audience="service-a").status_code == 403


def test_dev_header_ignored_outside_dev_mode(client, active_devices, monkeypatch):
    import mtls

    monkeypatch.setattr(mtls, "_DEV_MODE", False)
    assert _post_token(client, audience="service-a").status_code == 401


def test_jwks_endpoint(client):
    response = client.get("/.well-known/jwks.json")
    assert response.status_code == 200
    assert response.json()["keys"][0]["alg"] == "RS256"


def test_openid_configuration_endpoint(client):
    response = client.get("/.well-known/openid-configuration")
    assert response.status_code == 200
    assert response.json()["issuer"] == "https://auth.test"


def test_cors_allows_jyjwong_subdomains_only(client):
    allowed = client.options(
        "/auth/token",
        headers={"Origin": "https://app.jyjwong.com", "Access-Control-Request-Method": "POST"},
    )
    denied = client.options(
        "/auth/token",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "POST"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://app.jyjwong.com"
    assert "access-control-allow-origin" not in denied.headers
