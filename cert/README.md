# cert

SP certificate/key are only needed if you enable request/assertion/logout signing
(`SAML_SECURITY_*_SIGNED=true` or `SAML_SECURITY_WANT_ASSERTIONS_ENCRYPTED=true`).
By default all of those are `false`, so the demo app works without any cert mounted.

To generate a throwaway SP keypair for single mode:

```sh
openssl req -newkey rsa:3072 -new -x509 -days 3652 -nodes -out sp.crt -keyout sp.key
```

```txt
-----
Country Name (2 letter code) [AU]:AR
State or Province Name (full name) [Some-State]:CABA
Locality Name (eg, city) []:Buenos Aires
Organization Name (eg, company) [Internet Widgits Pty Ltd]:Identicum
Organizational Unit Name (eg, section) []:
Common Name (e.g. server FQDN or YOUR name) []:demoapp1
Email Address []:
```

Mount the resulting files at `/var/saml-demoapp/cert/sp.crt` and `/var/saml-demoapp/cert/sp.key`
(single mode), or `/var/saml-demoapp/cert/<app_name>.crt` / `<app_name>.key` (multi mode) —
see `DEMOAPP_CERT_DIR`. Alternatively set `SAML_SP_X509CERT` / `SAML_SP_PRIVATEKEY` directly,
or `sp_x509cert` / `sp_privatekey` in a multi-mode app's `.json` conf file.
