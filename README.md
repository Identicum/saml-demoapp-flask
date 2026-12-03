# saml-demoapp-flask

SAML 2.0 Service Provider (SP) demo app, built with Flask and OneLogin's [python3-saml](https://github.com/SAML-Toolkits/python3-saml) toolkit.
After login it shows the NameID, the attributes and the full assertion the IdP sent.

- Image: `ghcr.io/identicum/saml-demoapp-flask:latest`
- Listens on port **5000** inside the container (HTTP).
- Health check: `GET /health` returns `OK` (always at the root, in both modes).
- Logs go to stdout (`docker logs <container>`); verbosity set with `LOG_LEVEL` (e.g. `DEBUG`, `TRACE`).

## Modes

Pick one with the `DEMOAPP_MODE` environment variable:

| Mode     | What it serves                                   | Configured with                                       | Use it when                                   |
|----------|--------------------------------------------------|-------------------------------------------------------|-----------------------------------------------|
| `single` (default) | One SP, served at the root of the host (`/`) | Environment variables only                            | You need one demo SP                          |
| `multi`  | Any number of SPs, each under `/<app_name>/`      | One `.json` file per SP in a mounted directory, plus a few environment variables | You need several SPs from one container |

Both modes share the same routes, security settings and IdP handling; only where the per-SP settings come from differs.

---

## Single mode

### Required settings

| Variable                | Example                                                         | Notes |
|-------------------------|-----------------------------------------------------------------|-------|
| `DEMOAPP_MODE`          | `single`                                                        | Default; can be omitted. |
| `FLASK_SECRET_KEY`      | `some-random-string`                                            | Required; the app does not work with the empty default. |
| `SAML_SP_BASE_URL`      | `http://demoapp1`                                               | The URL the **browser** uses to reach this container, with no trailing slash or path. |
| `SAML_IDP_METADATA_URL` | `http://idp:8080/realms/demorealm/protocol/saml/descriptor`     | Fetched **by the container** at startup. Alternatively use the manual IdP fields (see [IdP configuration](#idp-configuration-metadata-url-vs-manual-fields)). |

Optional: `DEMOAPP_DISPLAY_NAME` (title shown in the UI) and `DEMOAPP_APP_NAME` (internal name, also the fallback display name; it is **not** part of any URL in single mode).

### Resulting SP values (register these at the IdP)

Derived from `SAML_SP_BASE_URL` (written as `{base}` below):

| SP setting                  | Value               | Binding        |
|-----------------------------|---------------------|----------------|
| Entity ID / client ID       | `{base}/` (**with** trailing slash) | — |
| Assertion Consumer Service  | `{base}/saml/acs`   | HTTP-POST      |
| Single Logout Service       | `{base}/saml/sls`   | HTTP-Redirect  |
| SP metadata                 | `{base}/saml/metadata` | —           |

### Example

```sh
docker run -d --name demoapp -p 80:5000 \
  -e DEMOAPP_MODE=single \
  -e FLASK_SECRET_KEY=change-me \
  -e DEMOAPP_DISPLAY_NAME=DemoApp1 \
  -e SAML_SP_BASE_URL=http://demoapp1 \
  -e SAML_IDP_METADATA_URL=http://idp:8080/realms/demorealm/protocol/saml/descriptor \
  ghcr.io/identicum/saml-demoapp-flask:latest
```

Same thing with Docker Compose:

```yaml
services:
  demoapp:
    image: ghcr.io/identicum/saml-demoapp-flask:latest
    ports:
      - 80:5000
    environment:
      - DEMOAPP_MODE=single
      - FLASK_SECRET_KEY=change-me
      - DEMOAPP_DISPLAY_NAME=DemoApp1
      - SAML_SP_BASE_URL=http://demoapp1
      - SAML_IDP_METADATA_URL=http://idp:8080/realms/demorealm/protocol/saml/descriptor
```

Browse to `http://demoapp1/` and click the login button.

---

## Multi mode

One container serves many SPs. Each SP is defined by one `.json` file in a configuration directory mounted into the container.

### Required settings

| Variable            | Example            | Notes |
|---------------------|--------------------|-------|
| `DEMOAPP_MODE`      | `multi`            | |
| `FLASK_SECRET_KEY`  | `some-random-string` | Required; the app does not work with the empty default. |
| `DEMOAPP_BASE_URL`  | `http://demoapps`  | The URL the **browser** uses to reach this container, with no trailing slash. Each app lives under `{DEMOAPP_BASE_URL}/<app_name>`. If it is not set, the container logs a warning and loads **no** apps. |
| `DEMOAPP_CONF_DIR`  | `/var/saml-demoapp/conf` | Optional; this is the default. Mount your `.json` files here. |

Container-wide settings (`SAML_STRICT`, `SAML_DEBUG`, all `SAML_SECURITY_*`) apply to **every** app. The `.json` files carry only what is specific to each app.

### How the `.json` files are read

- Every file matching `*.json` directly inside `DEMOAPP_CONF_DIR` becomes one app. Files with other extensions and subdirectories are ignored.
- **The file name (without `.json`) is the app name**, and the app name is the URL path prefix:
  `conf/demoapp1.json` → served at `{DEMOAPP_BASE_URL}/demoapp1/`.
- App names must be URL-safe. Prefer letters, digits, `-`, `_` and `.` (e.g. `demoapp1`, `hr-portal`, `app.b`). Do not name an app `health` or `static`, which are already routes at the root.
- Files are read **once at startup**. To add, remove or change an app, edit the files and restart the container.
- The file must be valid JSON: a syntax error stops the container from starting.
- The root URL `{DEMOAPP_BASE_URL}/` shows a list of links to all loaded apps.

### `.json` file fields

All fields are strings. Unknown fields are ignored.

| Field              | Required | Description |
|--------------------|----------|-------------|
| `display_name`     | no       | Title shown in the UI and in the app list. Defaults to the app name. |
| `idp_metadata_url` | yes, unless `idp_entity_id` + `idp_sso_url` + `idp_x509cert` are set | URL of the IdP's SAML metadata, fetched by the container at startup. Provides the IdP entityId, SSO/SLO URLs and signing certificate. |
| `idp_entity_id`    | no       | IdP entityId. Overrides the value from metadata. |
| `idp_sso_url`      | no       | IdP Single Sign-On URL (HTTP-Redirect binding). Overrides the value from metadata. |
| `idp_sls_url`      | no       | IdP Single Logout URL (HTTP-Redirect binding). Overrides the value from metadata. Needed for logout to work. |
| `idp_x509cert`     | no       | IdP signing certificate. Overrides the value from metadata. See [Putting certificates in JSON](#putting-certificates-in-json). |
| `sp_x509cert`      | no       | This SP's own certificate. Only needed when SP signing or encryption is enabled (see [Signing / encryption](#signing--encryption)). If not set, read from `{DEMOAPP_CERT_DIR}/<app_name>.crt` when that file exists. |
| `sp_privatekey`    | no       | This SP's own private key. Same rules as `sp_x509cert`; file fallback is `{DEMOAPP_CERT_DIR}/<app_name>.key`. |

Manual `idp_*` fields win over values parsed from metadata, field by field, so you can combine them (e.g. use metadata and override only `idp_sso_url`).

### `.json` examples

Minimal, which is the usual case, with the IdP described by its metadata URL:

```json
{
  "display_name": "DemoApp1",
  "idp_metadata_url": "http://idp:8080/realms/demorealm/protocol/saml/descriptor"
}
```

No metadata URL, with all IdP values set by hand:

```json
{
  "display_name": "DemoApp2",
  "idp_entity_id": "http://idp:8080/realms/demorealm",
  "idp_sso_url": "http://idp:8080/realms/demorealm/protocol/saml",
  "idp_sls_url": "http://idp:8080/realms/demorealm/protocol/saml",
  "idp_x509cert": "MIICozCCAYsCBgGQ...base64 body of the IdP signing cert on one line...Xw=="
}
```

Different apps can point at different IdPs or realms. Each file is independent:

```json
{
  "display_name": "Partner portal (realm B)",
  "idp_metadata_url": "http://idp:8080/realms/realm-b/protocol/saml/descriptor"
}
```

### Steps to add an app in multi mode

1. Choose an app name, e.g. `crm`. It must be URL-safe.
2. Create `<conf dir>/crm.json` with at least `idp_metadata_url` (and preferably `display_name`).
3. Register the SP at the IdP with these values (`{base}` = `DEMOAPP_BASE_URL`):

   | SP setting                 | Value                          | Binding       |
   |----------------------------|--------------------------------|---------------|
   | Entity ID / client ID      | `{base}/crm/` (**with** trailing slash) | — |
   | Assertion Consumer Service | `{base}/crm/saml/acs`          | HTTP-POST     |
   | Single Logout Service      | `{base}/crm/saml/sls`          | HTTP-Redirect |
   | SP metadata                | `{base}/crm/saml/metadata`     | —             |

   The IdP must **sign the assertion** (see [Signing / encryption](#signing--encryption)).
4. Restart the container, then check the logs for `Registered demo app 'crm' at /crm` and make sure no `INVALID SAML SETTINGS` or `Failed to fetch/parse IdP metadata` line appears.
5. Browse to `{base}/crm/`.

### Example

Directory layout on the host:

```
.
├── compose.yaml
└── conf/
    ├── demoapp1.json
    ├── demoapp2.json
    └── demoapp3.json
```

`compose.yaml`:

```yaml
services:
  demoapps:
    image: ghcr.io/identicum/saml-demoapp-flask:latest
    ports:
      - 80:5000
    environment:
      - DEMOAPP_MODE=multi
      - DEMOAPP_BASE_URL=http://demoapps
      - FLASK_SECRET_KEY=change-me
    volumes:
      - ./conf/:/var/saml-demoapp/conf/:ro
```

Or with `docker run`:

```sh
docker run -d --name demoapps -p 80:5000 \
  -e DEMOAPP_MODE=multi \
  -e DEMOAPP_BASE_URL=http://demoapps \
  -e FLASK_SECRET_KEY=change-me \
  -v "$PWD/conf:/var/saml-demoapp/conf:ro" \
  ghcr.io/identicum/saml-demoapp-flask:latest
```

This serves `http://demoapps/demoapp1/`, `http://demoapps/demoapp2/`, `http://demoapps/demoapp3/`, with an index of all three at `http://demoapps/`.

Each app keeps its own login session (session keys are prefixed with the app name), so logging out of one app does not clear the others locally. If the IdP still has an SSO session, logging in to a second app happens without a new password prompt.

---

## Registering the SP at the IdP

Whatever the IdP, each SP needs:

- **Entity ID / client ID**: `{sp base}/`, including the trailing slash. In single mode `{sp base}` is `SAML_SP_BASE_URL`; in multi mode it is `{DEMOAPP_BASE_URL}/<app_name>`.
- **ACS URL** `{sp base}/saml/acs`, HTTP-POST binding (also the valid redirect URI).
- **SLO URL** `{sp base}/saml/sls`, **HTTP-Redirect** binding (python3-saml does not support POST binding for logout).
- **Assertions signed** by the IdP. This is mandatory.
- **NameID format**: the SP requests `urn:oasis:names:tc:SAML:2.0:nameid-format:persistent`. Allow or force that format at the IdP.
- **Client signature required**: off, unless you enable SP request signing (`SAML_SECURITY_AUTHN_REQUESTS_SIGNED=true`) and provide an SP certificate.

You can also import the SP metadata from `{sp base}/saml/metadata` into the IdP.

Keycloak example (Terraform `keycloak_saml_client`, multi mode, app `demoapp1`):

```hcl
resource "keycloak_saml_client" "demoapp1" {
  realm_id                            = keycloak_realm.realm.id
  name                                = "demoapp1"
  client_id                           = "http://demoapps/demoapp1/"
  valid_redirect_uris                 = [ "http://demoapps/demoapp1/saml/acs" ]
  client_signature_required           = false
  sign_documents                      = false
  sign_assertions                     = true
  encrypt_assertions                  = false
  force_name_id_format                = true
  name_id_format                      = "persistent"
  logout_service_redirect_binding_url = "http://demoapps/demoapp1/saml/sls"
}
```

For single mode with `SAML_SP_BASE_URL=http://demoapp1`, use `client_id = "http://demoapp1/"`, ACS `http://demoapp1/saml/acs`, SLO `http://demoapp1/saml/sls`.

For Keycloak, the metadata URL is `{keycloak url}/realms/{realm}/protocol/saml/descriptor`.

## IdP configuration: metadata URL vs. manual fields

`SAML_IDP_METADATA_URL` (single mode) or `idp_metadata_url` (multi mode, per app) is the preferred way to configure the IdP. At startup the container fetches that URL and extracts the IdP's entityId, SSO/SLO endpoints (HTTP-Redirect binding) and **signing certificate**. The certificate is the important part (see the next section), and fetching it means a recreated realm with a new key needs only a container restart.

Two networks are involved here:

- The **metadata URL** is fetched by the container, so it must resolve and be reachable from inside the container (e.g. a Docker service name like `http://idp:8080/...`).
- The **SSO/SLO URLs inside the metadata** are used by the **browser**, so they must be reachable from the user's machine. Keycloak builds them from the hostname it was called with (unless `KC_HOSTNAME` is set). The local setup handles this by using the same name `idp` everywhere and mapping it in `/etc/hosts`.

The metadata is fetched only once, at startup. If the IdP is not up yet, the app starts with empty IdP settings and logs `Failed to fetch/parse IdP metadata` (and usually `INVALID SAML SETTINGS`). Start the IdP first (e.g. with a Compose `depends_on` health condition) or restart the demo app afterwards.

If you'd rather not depend on a live fetch, set the values directly. They take priority over anything parsed from metadata, field by field:

| env var (single)      | conf field (multi) | Meaning |
|-----------------------|--------------------|---------|
| `SAML_IDP_ENTITY_ID`  | `idp_entity_id`    | IdP entityId (Keycloak: `{keycloak url}/realms/{realm}`) |
| `SAML_IDP_SSO_URL`    | `idp_sso_url`      | SSO endpoint, HTTP-Redirect binding (Keycloak: `{keycloak url}/realms/{realm}/protocol/saml`) |
| `SAML_IDP_SLS_URL`    | `idp_sls_url`      | SLO endpoint, HTTP-Redirect binding (Keycloak: same as SSO) |
| `SAML_IDP_X509CERT`   | `idp_x509cert`     | IdP signing certificate |

Without a metadata URL, `entityId`, `sso_url` and `x509cert` are all required.

### Putting certificates in JSON

Certificate and key values (`idp_x509cert`, `sp_x509cert`, `sp_privatekey` and the matching env vars) can be either the full PEM or just the base64 body. In JSON the easiest form is the base64 body on a single line, with no `-----BEGIN/END-----` lines and no newlines:

```sh
grep -v -- '-----' idp.crt | tr -d '\n'     # paste the output as the JSON string value
```

A full PEM also works in JSON if the newlines are escaped as `\n`.

## Signing / encryption

**The IdP must sign the assertion (or the whole Response).** python3-saml always rejects a SAML Response that has neither a signed `<Response>` nor a signed `<Assertion>`, whatever the `SAML_SECURITY_WANT_*_SIGNED` settings say. Those flags only make the check stricter (e.g. require both to be signed); they cannot turn it off. So the app must know the IdP's signing certificate, which the metadata URL provides.

SP-side signing and encryption are optional and **off by default**. With the defaults, no SP certificate or key is needed. If you enable any of `SAML_SECURITY_AUTHN_REQUESTS_SIGNED`, `SAML_SECURITY_LOGOUT_REQUEST_SIGNED`, `SAML_SECURITY_LOGOUT_RESPONSE_SIGNED`, `SAML_SECURITY_WANT_ASSERTIONS_ENCRYPTED` or `SAML_SECURITY_WANT_NAMEID_ENCRYPTED`, provide an SP keypair and configure the IdP to match (e.g. client signature required, or encrypt assertions with the SP's cert).

Generate a throwaway SP keypair:

```sh
openssl req -newkey rsa:3072 -new -x509 -days 3652 -nodes -subj "/CN=demoapp1" -out sp.crt -keyout sp.key
```

Provide it in one of these ways:

| Mode   | Inline                                         | As files (in `DEMOAPP_CERT_DIR`, default `/var/saml-demoapp/cert`) |
|--------|------------------------------------------------|---------------------------------------------------------------------|
| single | `SAML_SP_X509CERT` / `SAML_SP_PRIVATEKEY`       | `sp.crt` / `sp.key` |
| multi  | `sp_x509cert` / `sp_privatekey` in the app's `.json` | `<app_name>.crt` / `<app_name>.key` (one pair per app) |

Inline values take priority over files. Example for multi mode with files: mount `./cert/` at `/var/saml-demoapp/cert/:ro` containing `demoapp1.crt` and `demoapp1.key`.

## Routes

Each app exposes these routes under its prefix (none in single mode, `/<app_name>` in multi mode):

| Route            | Description                                                    |
|------------------|----------------------------------------------------------------|
| `/`              | Login button (redirects to `/saml/attrs` if already logged in) |
| `/saml/login`    | Starts SP-initiated SSO                                         |
| `/saml/acs`      | Assertion Consumer Service (HTTP-POST binding)                 |
| `/saml/attrs`    | Shows NameID, attributes (with FriendlyName) and the raw and pretty-printed assertion |
| `/saml/logout`   | Starts SP-initiated SLO                                         |
| `/saml/sls`      | Single Logout Service (HTTP-Redirect binding)                  |
| `/saml/metadata` | SP metadata XML                                                |

Always at the root, in both modes:

| Route     | Description |
|-----------|-------------|
| `/health` | Returns `OK`, for container health checks |
| `/`       | Multi mode only: list of all loaded apps |

## Environment variables

| Variable                                  | Applies to | Default | Description |
|-------------------------------------------|------------|---------|-------------|
| `DEMOAPP_MODE`                            | both       | `single` | `single` or `multi`. Any other value stops the container. |
| `FLASK_SECRET_KEY`                        | both       | *(empty)* | **Required.** Flask session signing key. |
| `LOG_LEVEL`                               | both       | `DEBUG` | Log verbosity (`TRACE`, `DEBUG`, `INFO`, ...). At `DEBUG` the AuthnRequest and SAMLResponse XML are logged. |
| `DEMOAPP_CERT_DIR`                        | both       | `/var/saml-demoapp/cert` | Where SP cert/key files are looked up. |
| `DEMOAPP_APP_NAME`                        | single     | `demoapp` | Internal app name; fallback display name. |
| `DEMOAPP_DISPLAY_NAME`                    | single     | `demoapp` | Title shown in the UI. |
| `SAML_SP_BASE_URL`                        | single     | *(empty)* | **Required in single mode.** Browser-facing base URL; entityId/ACS/SLS are derived from it. |
| `SAML_SP_X509CERT` / `SAML_SP_PRIVATEKEY` | single     | *(empty)* | Inline SP cert/key (else read from `DEMOAPP_CERT_DIR/sp.{crt,key}`). |
| `SAML_IDP_METADATA_URL`                   | single     | *(empty)* | IdP metadata URL; preferred way to configure the IdP. |
| `SAML_IDP_ENTITY_ID` / `SAML_IDP_SSO_URL` / `SAML_IDP_SLS_URL` / `SAML_IDP_X509CERT` | single | *(empty)* | Manual IdP fields; override metadata field by field. |
| `DEMOAPP_BASE_URL`                        | multi      | *(empty)* | **Required in multi mode.** Browser-facing base URL; each app is at `{DEMOAPP_BASE_URL}/<app_name>`. |
| `DEMOAPP_CONF_DIR`                        | multi      | `/var/saml-demoapp/conf` | Directory with one `.json` file per app. |
| `SAML_STRICT`                             | both       | `false` | python3-saml `strict` setting. |
| `SAML_DEBUG`                              | both       | `true`  | python3-saml `debug` setting. |
| `SAML_SECURITY_AUTHN_REQUESTS_SIGNED`     | both       | `false` | Sign AuthnRequests (needs SP cert/key). |
| `SAML_SECURITY_LOGOUT_REQUEST_SIGNED`     | both       | `false` | Sign LogoutRequests (needs SP cert/key). |
| `SAML_SECURITY_LOGOUT_RESPONSE_SIGNED`    | both       | `false` | Sign LogoutResponses (needs SP cert/key). |
| `SAML_SECURITY_WANT_MESSAGES_SIGNED`      | both       | `false` | Require the `<Response>` itself to be signed. |
| `SAML_SECURITY_WANT_ASSERTIONS_SIGNED`    | both       | `false` | Require the `<Assertion>` to be signed. |
| `SAML_SECURITY_WANT_ASSERTIONS_ENCRYPTED` | both       | `false` | Require encrypted assertions (needs SP cert/key). |
| `SAML_SECURITY_WANT_NAMEID_ENCRYPTED`     | both       | `false` | Require an encrypted NameID (needs SP cert/key). |
| `SAML_SECURITY_SIGNATURE_ALGORITHM`       | both       | `http://www.w3.org/2001/04/xmldsig-more#rsa-sha256` | Signature algorithm for SP-signed messages. |
| `SAML_SECURITY_DIGEST_ALGORITHM`          | both       | `http://www.w3.org/2001/04/xmlenc#sha256` | Digest algorithm for SP-signed messages. |
| `SAML_SECURITY_ALLOW_SINGLE_LABEL_DOMAINS`| both       | `true`  | Allow single-label hostnames such as `http://idp` or `http://demoapp1` in URLs. Leave on for Docker service names. |

Booleans accept `true`/`1`/`yes`; anything else is false.

In multi mode, all `SAML_SECURITY_*`, `SAML_STRICT` and `SAML_DEBUG` variables apply to all apps.

## Troubleshooting

Check the startup logs first. For each app the container logs its resolved settings (`sp.entityId`, ACS/SLS URLs, `idp.entityId`, IdP SSO/SLO URLs, whether an IdP cert was found).

| Symptom | Likely cause |
|---------|--------------|
| `Failed to fetch/parse IdP metadata` | The metadata URL is not reachable from inside the container, or the IdP was not up yet. Fix the URL or network, then restart. |
| `INVALID SAML SETTINGS` | Missing IdP entityId/SSO URL/cert (usually because the metadata fetch failed), or a malformed URL. |
| Browser can't reach the IdP after clicking login | The SSO URL in the IdP metadata uses a hostname only resolvable inside Docker. Make it resolvable from the browser (e.g. `/etc/hosts`) or set `idp_sso_url` / `SAML_IDP_SSO_URL` manually. |
| IdP error "invalid requester" / "client not found" | The IdP client ID does not exactly match the SP entityId. Remember the **trailing slash**: `{sp base}/`. |
| IdP error "invalid redirect uri" | The ACS URL registered at the IdP doesn't match `{sp base}/saml/acs`. |
| `Not authenticated` page mentioning signature | The IdP isn't signing the assertion, or the cert the app has is not the IdP's current signing cert (restart to fetch the metadata again). |
| `Not authenticated` page mentioning destination / recipient (only with `SAML_STRICT=true`) | `SAML_SP_BASE_URL` / `DEMOAPP_BASE_URL` doesn't match the URL the browser uses. |
| `sp.entityId='/'` in the logs (single mode) | `SAML_SP_BASE_URL` is not set. |
| `DEMOAPP_BASE_URL is not set; no demo apps will be loaded` (multi mode) | Set `DEMOAPP_BASE_URL` and restart. Until then no app is loaded; only `/health` and an empty index page respond. |
| An app from `conf/` is missing in multi mode | The file doesn't end in `.json`, isn't directly inside `DEMOAPP_CONF_DIR`, or the container wasn't restarted after adding it. |
| Container exits at startup in multi mode | Invalid JSON in one of the files. |
| Logout doesn't reach the IdP | No IdP SLO URL (not in metadata and `idp_sls_url` / `SAML_IDP_SLS_URL` not set), or the IdP's SLO URL for this client isn't set with the HTTP-Redirect binding. |

Behind a TLS-terminating reverse proxy, set the base URL to the public `https://...` URL and keep `SAML_STRICT=false` (the default). The app sees the proxy's internal `http` request, so strict destination checks would fail.

## Local testing (from this repository)

The repository includes complete Compose setups with Keycloak, realm/clients/user provisioning (Terraform via `sherpa-deploy`) and the demo app: `localhost/single/` and `localhost/multi/`.

```sh
docker build -t ghcr.io/identicum/saml-demoapp-flask:latest .
cd localhost/single && docker compose up   # or: cd localhost/multi
```

- Add `127.0.0.1 demoapp1 demoapps idp` to `/etc/hosts`.
- Single mode: browse to `http://demoapp1/`. Multi mode: browse to `http://demoapps/` (or `http://demoapps/demoapp1/`).
- Keycloak admin console: `http://idp:8080` (admin / admin).
- Demo user: `demo` / `demo`.
- The Compose files mount `../../app/` into the container with `FLASK_DEBUG=1`, so code changes reload automatically.
