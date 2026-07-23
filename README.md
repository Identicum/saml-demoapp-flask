# saml-demoapp-flask

SAMLv2 SP demo app, built with Flask and OneLogin's [python3-saml](https://github.com/SAML-Toolkits/python3-saml) toolkit.

## Modes
Modes are selected with `DEMOAPP_MODE` environment variable:

### single mode
One SP configured entirely from environment variables

View example [here](./localhost/single/compose.yaml)


The SP's entityId/ACS/SLS URLs are derived from `SAML_SP_BASE_URL`
(`{base}/`, `{base}/saml/acs`, `{base}/saml/sls`) — no need to set them individually.

## multi mode
Any number of SPs served from one container, each mounted as a small `.json` file in a `conf/` directory.
Each app is served under its own path prefix (`/<app_name>/...`).

View example [here](./localhost/multi/compose.yaml)
One `.json` file per app in the mounted `conf/` directory.
The filename (without extension) becomes the app's name and URL path prefix, e.g. `conf/demoapp1.json` -> `{DEMOAPP_BASE_URL}/demoapp1/`.
Apps are discovered once at startup — add/remove a file and restart the container to pick it up.

```json
{
  "display_name": "DemoApp1",
  "idp_metadata_url": "http://idp:8080/realms/demorealm/protocol/saml/descriptor"
}
```



## Routes

Each app (the single app, or each `<app_name>` in multi mode) exposes, under its prefix:

| Route            | Description                                                    |
|------------------|----------------------------------------------------------------|
| `/`              | Login button (redirects to `/saml/attrs` if already logged in) |
| `/saml/login`    | Initiates SP-initiated SSO                                     |
| `/saml/acs`      | Assertion Consumer Service (POST binding)                      |
| `/saml/attrs`    | Shows NameID, attributes, and the raw/pretty-printed assertion |
| `/saml/logout`   | Initiates SP-initiated SLO                                     |
| `/saml/sls`      | Single Logout Service                                          |
| `/saml/metadata` | SP metadata XML                                                |

`/health` (no prefix) is always available for container health checks.

## IdP configuration: metadata URL vs. manual fields

`SAML_IDP_METADATA_URL` (single mode) / `idp_metadata_url` (multi mode, per app) is the preferred way to point at the IdP: at startup the app fetches that URL (Keycloak realms serve their SAML IdP metadata, including the current signing certificate, at `.../protocol/saml/descriptor`) and extracts the IdP's entityId, SSO/SLO endpoints, and **signing certificate**. That last part matters — see below.

Only `idp_metadata_url` (or the `idp_entity_id`/`idp_sso_url` manual pair, see below) is required; everything else is optional. The SP's entityId/ACS/SLS URLs are derived the same way as single mode, from `DEMOAPP_BASE_URL` + the app name.

If you'd rather not depend on a live fetch (metadata endpoint not reachable at startup, or you want to pin specific values), set these instead — they take priority over anything parsed from metadata, field by field:

| env var (single) | conf field (multi) |
|---|---|
| `SAML_IDP_ENTITY_ID` | `idp_entity_id` |
| `SAML_IDP_SSO_URL` | `idp_sso_url` |
| `SAML_IDP_SLS_URL` | `idp_sls_url` |
| `SAML_IDP_X509CERT` | `idp_x509cert` |

## Signing / encryption

`SAML_SECURITY_*` request/logout signing is off by default. **Response/assertion signing is not optional**, though: python3-saml unconditionally rejects a SAML Response that has neither a signed `<Response>` nor a signed `<Assertion>`, regardless of any `SAML_SECURITY_WANT_*_SIGNED` setting — those flags only raise the bar (e.g. require signing on both), they don't lower it.
So the IdP must sign at least the assertion, and this app must know the IdP's certificate to validate it — which is exactly what `SAML_IDP_METADATA_URL` / `idp_metadata_url` gives you for free.
The Keycloak clients in `localhost/*/keycloak-objects/` are configured with `sign_assertions = true` accordingly.

SP-side signing (`SAML_SECURITY_AUTHN_REQUESTS_SIGNED`, etc.) is genuinely optional; see [cert/README.md](cert/README.md) if you want to exercise that path.

## Environment variables

| Variable                                  | Applies to | Description                                             |
|-------------------------------------------|------------|-----------------------------------------------------------|
| `DEMOAPP_MODE`                            | both       | `single` or `multi`                                        |
| `FLASK_SECRET_KEY`                        | both       | Flask session signing key                                  |
| `DEMOAPP_CERT_DIR`                        | both       | Dir to look for SP cert/key files (default `/var/saml-demoapp/cert`) |
| `DEMOAPP_APP_NAME`                        | single     | App name / display name fallback                           |
| `DEMOAPP_DISPLAY_NAME`                    | single     | Display name shown in the UI                                |
| `SAML_SP_BASE_URL`                        | single     | Base URL for this SP (entityId/ACS/SLS are derived from it) |
| `SAML_SP_X509CERT` / `SAML_SP_PRIVATEKEY` | single     | Inline SP cert/key (else read from `DEMOAPP_CERT_DIR/sp.{crt,key}`) |
| `SAML_IDP_METADATA_URL`                   | single     | IdP metadata URL — preferred way to configure the IdP side (see above) |
| `SAML_IDP_ENTITY_ID` / `_SSO_URL` / `_SLS_URL` / `_X509CERT` | single | Manual IdP fields, override metadata field-by-field |
| `DEMOAPP_CONF_DIR`                        | multi      | Dir with one `.json` file per app (default `/var/saml-demoapp/conf`) |
| `DEMOAPP_BASE_URL`                        | multi      | Base URL demoapps are served from, e.g. `http://demoapps`   |
| `SAML_STRICT`                             | both       | python3-saml `strict` setting (default `false`)             |
| `SAML_DEBUG`                              | both       | python3-saml `debug` setting (default `true`)               |
| `SAML_SECURITY_AUTHN_REQUESTS_SIGNED`     | both       | default `false`                                              |
| `SAML_SECURITY_LOGOUT_REQUEST_SIGNED`     | both       | default `false`                                              |
| `SAML_SECURITY_LOGOUT_RESPONSE_SIGNED`    | both       | default `false`                                              |
| `SAML_SECURITY_WANT_MESSAGES_SIGNED`      | both       | default `false`                                              |
| `SAML_SECURITY_WANT_ASSERTIONS_SIGNED`    | both       | default `false`                                              |
| `SAML_SECURITY_WANT_ASSERTIONS_ENCRYPTED` | both       | default `false`                                              |
| `SAML_SECURITY_WANT_NAMEID_ENCRYPTED`     | both       | default `false`                                              |
| `SAML_SECURITY_SIGNATURE_ALGORITHM`       | both       | default rsa-sha256                                           |
| `SAML_SECURITY_DIGEST_ALGORITHM`          | both       | default rsa-sha256                                           |

In multi mode, all `SAML_SECURITY_*` / `SAML_STRICT` / `SAML_DEBUG` variables apply container-wide, to all apps; per-app `.json` files only carry what's specific to that app (display name, IdP, and optionally a distinct SP cert/key).

## Local testing

```sh
docker build -t ghcr.io/identicum/saml-demoapp-flask:latest .
cd localhost/single && docker compose up   # or localhost/multi
```

- Add `127.0.0.1 demoapp1 demoapps idp` `/etc/hosts`.
Browse to `http://demoapp1/` or `http://demoapps/demoapp1/`.
Keycloak admin console at `http://idp:8080` (admin/admin).
Demo user: `demo` / `demo`.
