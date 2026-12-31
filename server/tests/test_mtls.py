from types import SimpleNamespace

import mtls


def _request(event=None, headers=None):
    return SimpleNamespace(
        scope={"aws.event": event} if event is not None else {},
        headers=headers or {},
    )


def _event(subject_dn):
    return {"requestContext": {"authentication": {"clientCert": {"subjectDN": subject_dn}}}}


def test_extracts_cn_from_verified_cert():
    request = _request(_event("CN=my-laptop,O=Obsidian"))
    assert mtls.get_verified_device_id(request) == "my-laptop"


def test_no_event_means_no_device():
    assert mtls.get_verified_device_id(_request()) is None


def test_event_without_client_cert():
    assert mtls.get_verified_device_id(_request({"requestContext": {}})) is None


def test_cert_without_cn():
    assert mtls.get_verified_device_id(_request(_event("O=Obsidian"))) is None


def test_dev_header_requires_dev_mode(monkeypatch):
    request = _request(headers={"x-dev-device-id": "spoofed"})
    monkeypatch.setattr(mtls, "_DEV_MODE", False)
    assert mtls.get_verified_device_id(request) is None

    monkeypatch.setattr(mtls, "_DEV_MODE", True)
    assert mtls.get_verified_device_id(request) == "spoofed"
