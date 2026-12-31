import time

import pytest
from authlib.jose import jwt

import auth


def _decode(token: str, signing_key, audience: str | None = None) -> dict:
    claims_options = {"iss": {"essential": True, "value": auth._ISSUER}}
    if audience:
        claims_options["aud"] = {"essential": True, "value": audience}
    claims = jwt.decode(token, signing_key, claims_options=claims_options)
    claims.validate()
    return dict(claims)


def test_issue_token_claims(signing_key):
    before = int(time.time())
    result = auth.issue_token("laptop", "service-a")

    claims = _decode(result["access_token"], signing_key, audience="service-a")
    assert claims["iss"] == auth._ISSUER
    assert claims["sub"] == "laptop"
    assert claims["aud"] == "service-a"
    assert claims["iat"] >= before
    assert claims["exp"] - claims["iat"] == auth._TOKEN_TTL_SECONDS
    assert result["token_type"] == "bearer"
    assert result["expires_in"] == auth._TOKEN_TTL_SECONDS


def test_token_for_one_audience_is_rejected_by_another(signing_key):
    token = auth.issue_token("laptop", "service-a")["access_token"]

    with pytest.raises(Exception, match="aud"):
        _decode(token, signing_key, audience="service-b")


def test_each_token_has_a_unique_jti(signing_key):
    first = _decode(auth.issue_token("laptop", "service-a")["access_token"], signing_key)
    second = _decode(auth.issue_token("laptop", "service-a")["access_token"], signing_key)
    assert first["jti"] != second["jti"]


def test_jwks_exposes_only_public_material(signing_key):
    (key,) = auth.jwks()["keys"]

    assert key["kid"] == signing_key.thumbprint()
    assert key["alg"] == "RS256"
    assert key["use"] == "sig"
    assert "d" not in key  # no private exponent


def test_token_header_kid_matches_jwks(signing_key):
    token = auth.issue_token("laptop", "service-a")["access_token"]
    header_b64 = token.split(".")[0]
    import base64
    import json

    header = json.loads(base64.urlsafe_b64decode(header_b64 + "=" * (-len(header_b64) % 4)))
    assert header["kid"] == auth.jwks()["keys"][0]["kid"]
    assert header["alg"] == "RS256"


def test_openid_configuration():
    doc = auth.openid_configuration()
    assert doc["issuer"] == auth._ISSUER
    assert doc["token_endpoint"] == f"{auth._ISSUER}/auth/token"
    assert doc["jwks_uri"] == auth._JWKS_URI


class TestResolveAudience:
    def test_requested_allowed_audience(self):
        assert auth.resolve_audience("service-b") == "service-b"

    def test_whitespace_is_trimmed(self):
        assert auth.resolve_audience("  service-b ") == "service-b"

    @pytest.mark.parametrize("requested", [None, "", "   "])
    def test_missing_audience_is_rejected(self, requested):
        with pytest.raises(auth.InvalidAudienceError, match="required"):
            auth.resolve_audience(requested)

    def test_unknown_audience_is_rejected(self):
        with pytest.raises(auth.InvalidAudienceError):
            auth.resolve_audience("service-evil")

    def test_nothing_allowed_when_allowlist_empty(self, monkeypatch):
        monkeypatch.setattr(auth, "_ALLOWED_AUDIENCES", frozenset())
        with pytest.raises(auth.InvalidAudienceError):
            auth.resolve_audience("service-a")
