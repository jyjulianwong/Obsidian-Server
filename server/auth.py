import os
import time
import uuid
from functools import lru_cache

import boto3
from authlib.jose import JsonWebKey, jwt

_ISSUER = os.environ.get("OBSIDIAN_ISSUER", "")
_JWKS_URI = os.environ.get("OBSIDIAN_JWKS_URI", "")
_SIGNING_KEY_PARAM = os.environ["OBSIDIAN_SIGNING_KEY_SSM_PARAM"]
_TOKEN_TTL_SECONDS = int(os.environ.get("OBSIDIAN_TOKEN_TTL_SECONDS", "3600"))


def _parse_csv(value: str) -> frozenset[str]:
    return frozenset(item.strip() for item in value.split(",") if item.strip())


# Audiences (resource servers) a token may be issued for. Every token carries
# exactly one `aud`, and each resource server must reject tokens whose `aud`
# is not its own identifier — otherwise a token sent to service A could be
# replayed against service B, since both trust Obsidian's signing key.
_ALLOWED_AUDIENCES = _parse_csv(os.environ.get("OBSIDIAN_ALLOWED_AUDIENCES", ""))


class InvalidAudienceError(ValueError):
    """The requested audience is missing or not one Obsidian issues tokens for."""


def resolve_audience(requested: str | None) -> str:
    audience = (requested or "").strip()
    if not audience:
        raise InvalidAudienceError("audience is required")
    if audience not in _ALLOWED_AUDIENCES:
        raise InvalidAudienceError("audience is not recognized")
    return audience


@lru_cache(maxsize=1)
def _signing_key() -> JsonWebKey:
    # Cached per warm Lambda execution environment — one SSM read per cold start.
    ssm = boto3.client("ssm")
    param = ssm.get_parameter(Name=_SIGNING_KEY_PARAM, WithDecryption=True)
    pem = param["Parameter"]["Value"].encode("utf-8")
    key = JsonWebKey.import_key(pem, {"kty": "RSA"})
    return key


def issue_token(device_id: str, audience: str) -> dict:
    key = _signing_key()
    now = int(time.time())
    header = {"alg": "RS256", "kid": key.thumbprint()}
    payload = {
        "iss": _ISSUER,
        "sub": device_id,
        "aud": audience,
        "iat": now,
        "exp": now + _TOKEN_TTL_SECONDS,
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(header, payload, key)
    return {
        "access_token": token.decode("utf-8"),
        "token_type": "bearer",
        "expires_in": _TOKEN_TTL_SECONDS,
    }


def jwks() -> dict:
    key = _signing_key()
    public_jwk = key.as_dict(is_private=False)
    public_jwk["kid"] = key.thumbprint()
    public_jwk["use"] = "sig"
    public_jwk["alg"] = "RS256"
    return {"keys": [public_jwk]}


def openid_configuration() -> dict:
    # Obsidian isn't a full OIDC provider — there's no authorization endpoint,
    # user login, or id_token; a device authenticates itself with an mTLS
    # client cert and gets an access token directly. This document is really
    # OAuth 2.0 Authorization Server Metadata (RFC 8414) published at the
    # conventional OIDC discovery path, since that's where most tooling looks
    # first. jwks_uri deliberately points at the separate public JWKS domain
    # (see OBSIDIAN_JWKS_URI) rather than a path under the issuer, which
    # requires a client certificate on every route.
    return {
        "issuer": _ISSUER,
        "token_endpoint": f"{_ISSUER}/auth/token",
        "jwks_uri": _JWKS_URI,
        "token_endpoint_auth_methods_supported": ["tls_client_auth"],
        "grant_types_supported": ["client_credentials"],
        "response_types_supported": [],
    }
