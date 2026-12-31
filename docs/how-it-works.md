# How it works

There are two independent paths through Obsidian: **issuing** a token to a
trusted device, and **verifying** that token in one of your other services.
They never talk to each other directly — that's the whole point.

## 1. Issuing a token

```mermaid
sequenceDiagram
    participant D as Device<br/>(installed client cert)
    participant GW as API Gateway<br/>auth.jyjwong.com (mTLS)
    participant L as Lambda<br/>(FastAPI + Mangum)
    participant DB as DynamoDB<br/>devices table

    D->>GW: POST /auth/token<br/>(TLS handshake presents client cert)
    GW->>GW: Verify cert against S3 truststore
    GW->>L: Forward request, verified cert CN attached
    L->>L: Extract device_id from CN
    L->>DB: Look up device_id
    DB-->>L: active | revoked | not found
    alt device is active
        L->>L: Sign JWT (RS256) with key from SSM
        L-->>D: 200 { access_token, expires_in }
    else revoked or unknown
        L-->>D: 401 Unauthorized
    end
```

The certificate check happens at **API Gateway**, before your application
code ever runs — an unrecognized certificate never reaches the Lambda. The
DynamoDB lookup is the one piece of *revocable* state in the whole flow: the
certificate alone only proves the device was provisioned once, not that
it's still trusted today.

## 2. Verifying a token

The device now holds a JWT and calls one of your other projects' APIs
directly — Obsidian is not in this path at all.

```mermaid
sequenceDiagram
    participant D as Device
    participant API as Your API<br/>(e.g. api.jyjwong.com)
    participant JWKS as jwks.jyjwong.com<br/>(no mTLS)

    Note over API,JWKS: First request only — JWKS is cached after this
    API->>JWKS: GET /.well-known/jwks.json
    JWKS-->>API: Public signing key(s)

    D->>API: GET /reports<br/>Authorization: Bearer <token>
    API->>API: Verify signature (local, using cached JWKS)
    API->>API: Check iss, aud (must be this API), exp, required claims
    alt valid
        API-->>D: 200 { ... }
    else invalid or expired
        API-->>D: 401 Unauthorized
    end
```

Two details matter here:

- **JWKS is served on a separate domain with no mTLS** (`jwks.jyjwong.com`,
  not `auth.jyjwong.com`). API Gateway enforces mTLS for *every* route under
  a custom domain, including `/.well-known/jwks.json` — a resource server
  with no device certificate of its own would get a TLS-level connection
  reset trying to fetch it from the issuer's domain.
- **Verification is entirely local.** `PyJWKClient` (or your language's
  equivalent) fetches the JWKS once and re-fetches only if it sees an
  unrecognized `kid` — there's no per-request network call to Obsidian.

See the **[API examples](examples/index.md)** for what this looks like in
actual code.

### A note on `/.well-known/openid-configuration`

Obsidian also serves an OIDC/RFC 8414-style discovery document — but at
`https://auth.jyjwong.com/.well-known/openid-configuration`, not on the JWKS
domain. That placement isn't a choice: the discovery spec requires the
document to live at a fixed path under the *issuer*, and requires the
`issuer` field inside it to match the URL it was fetched from. Since
`auth.jyjwong.com` is the issuer, and mTLS applies to every route under it,
the discovery document itself needs a device certificate to fetch — even
though its own `jwks_uri` field points at the certificate-free
`jwks.jyjwong.com`. A resource server with no device cert can't bootstrap
itself from discovery; it still needs `jwks_url` distributed out of band,
exactly as described above. Treat this endpoint as being for tooling that
already holds a device certificate, not as a replacement for that.

## Audiences

Every token carries an `aud` claim naming the single resource server it was
issued for. The device asks for one with `POST /auth/token?audience=<id>`;
Obsidian refuses identifiers that aren't on its `allowed_audiences` list.
Each resource server verifies `aud` equals its own identifier, so a token
captured by or sent to one service is useless against any other. The
audience travels in the query string rather than a JSON body so browser
callers stay simple CORS requests (a preflight carries no client
certificate, which the mTLS domain would reject).

## Revocation

Because the trust decision (active vs. revoked) lives in DynamoDB rather
than in the certificate itself, revoking a device is instant and doesn't
require touching the CA:

- Mark the device revoked → its very next `/auth/token` request is refused.
- Any token issued *before* revocation keeps working until it naturally
  expires (default: one hour) — Obsidian issues short-lived tokens
  specifically so this window stays small.
- Device certificates also expire on their own (90 days by default), so a
  device you forget to revoke stops working regardless.
