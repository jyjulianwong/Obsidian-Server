"""Drop this into any other FastAPI project to require a valid Obsidian
access token on a route. Verifies the JWT's signature against Obsidian's
JWKS locally — no network call back to Obsidian on every request.

Install:  pip install "pyjwt[crypto]"

Usage:
    from fastapi_verify_token import require_device

    @app.get("/reports")
    def reports(device_id: str = Depends(require_device)):
        ...
"""

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient

OBSIDIAN_ISSUER = "https://auth.jyjwong.com"  # set to your Obsidian deployment — checked against the JWT's `iss` claim
OBSIDIAN_AUDIENCE = "my-service"  # this service's own identifier — must be listed in Obsidian's `allowed_audiences` and requested by clients via /auth/token?audience=. Rejects tokens minted for any other service.
OBSIDIAN_JWKS_URL = "https://jwks.jyjwong.com/.well-known/jwks.json"  # set to your Obsidian deployment's public JWKS domain (terraform output jwks_url) — deliberately NOT under OBSIDIAN_ISSUER, which requires a client certificate

# PyJWKClient caches keys in-memory and only re-fetches the JWKS when it sees
# an unrecognized `kid` — cheap enough to construct once at import time.
_jwk_client = PyJWKClient(OBSIDIAN_JWKS_URL)


def require_device(authorization: str = Header(...)) -> str:
    """FastAPI dependency: returns the authenticated device_id, or raises 401."""
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ")

    try:
        signing_key = _jwk_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=OBSIDIAN_ISSUER,
            audience=OBSIDIAN_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid token: {exc}") from exc

    return payload["sub"]  # device_id
