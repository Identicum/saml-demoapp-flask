import os

from onelogin.saml2.idp_metadata_parser import OneLogin_Saml2_IdPMetadataParser


def _env_bool(name, default="false"):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes")


def _read_cert_file(path):
    if path and os.path.isfile(path):
        with open(path) as f:
            return f.read()
    return ""


def _security_settings():
    return {
        "authnRequestsSigned": _env_bool("SAML_SECURITY_AUTHN_REQUESTS_SIGNED"),
        "logoutRequestSigned": _env_bool("SAML_SECURITY_LOGOUT_REQUEST_SIGNED"),
        "logoutResponseSigned": _env_bool("SAML_SECURITY_LOGOUT_RESPONSE_SIGNED"),
        "wantMessagesSigned": _env_bool("SAML_SECURITY_WANT_MESSAGES_SIGNED"),
        "wantAssertionsSigned": _env_bool("SAML_SECURITY_WANT_ASSERTIONS_SIGNED"),
        "wantAssertionsEncrypted": _env_bool("SAML_SECURITY_WANT_ASSERTIONS_ENCRYPTED"),
        "wantNameIdEncrypted": _env_bool("SAML_SECURITY_WANT_NAMEID_ENCRYPTED"),
        "signatureAlgorithm": os.environ.get("SAML_SECURITY_SIGNATURE_ALGORITHM", "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"),
        "digestAlgorithm": os.environ.get("SAML_SECURITY_DIGEST_ALGORITHM", "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"),
        # python3-saml's settings validator rejects bare hostnames like "idp" or "demoapp1"
        # (no dot, not "localhost") unless this is set. Our docker-compose demos rely on
        # single-word service names, so default it on.
        "allowSingleLabelDomains": _env_bool("SAML_SECURITY_ALLOW_SINGLE_LABEL_DOMAINS", "true"),
    }


def _resolve_idp(app_name, metadata_url, manual, logger):
    """
    Resolve the IdP's entityId/SSO/SLO/signing-cert.

    python3-saml always requires a signature on either the Response or the
    Assertion (this is unconditional, not gated by 'strict' or the
    'want*Signed' security flags), so the SP must know the IdP's signing
    certificate. Rather than have that pasted in by hand (and go stale every
    time the demo realm is recreated), fetch it from the IdP's own SAML
    metadata endpoint, the same way saml-demoapp-php does via
    SIMPLESAML_IDP_METADATA_URL. Any manually-set field wins over what was
    parsed from metadata.
    """
    idp = {"entityId": "", "sso_url": "", "sls_url": "", "x509cert": ""}

    if metadata_url:
        logger.info("[{}] Fetching IdP metadata from '{}'", app_name, metadata_url)
        try:
            parsed = OneLogin_Saml2_IdPMetadataParser.parse_remote(metadata_url)
            parsed_idp = parsed.get("idp", {})
            idp["entityId"] = parsed_idp.get("entityId", "")
            idp["sso_url"] = parsed_idp.get("singleSignOnService", {}).get("url", "")
            idp["sls_url"] = parsed_idp.get("singleLogoutService", {}).get("url", "")
            idp["x509cert"] = parsed_idp.get("x509cert", "")
        except Exception as e:
            logger.error("[{}] Failed to fetch/parse IdP metadata from '{}': {}", app_name, metadata_url, e)

    for key, value in manual.items():
        if value:
            idp[key] = value

    return idp


def build_settings(app_name, app_conf, logger):
    """
    Build a python3-saml settings dict for one app.
    app_conf is None in single mode (everything comes from env vars).
    app_conf is the dict loaded from that app's conf/<app_name>.json in multi mode.
    """
    cert_dir = os.environ.get("DEMOAPP_CERT_DIR", "/var/saml-demoapp/cert")

    if app_conf is None:
        base_url = os.environ["SAML_SP_BASE_URL"].rstrip("/")
        display_name = os.environ.get("DEMOAPP_DISPLAY_NAME", app_name)
        idp = _resolve_idp(
            app_name,
            os.environ.get("SAML_IDP_METADATA_URL", ""),
            {
                "entityId": os.environ.get("SAML_IDP_ENTITY_ID", ""),
                "sso_url": os.environ.get("SAML_IDP_SSO_URL", ""),
                "sls_url": os.environ.get("SAML_IDP_SLS_URL", ""),
                "x509cert": os.environ.get("SAML_IDP_X509CERT", ""),
            },
            logger,
        )
        sp_x509cert = os.environ.get("SAML_SP_X509CERT", "") or _read_cert_file(os.path.join(cert_dir, "sp.crt"))
        sp_privatekey = os.environ.get("SAML_SP_PRIVATEKEY", "") or _read_cert_file(os.path.join(cert_dir, "sp.key"))
    else:
        demoapp_base_url = os.environ["DEMOAPP_BASE_URL"].rstrip("/")
        base_url = f"{demoapp_base_url}/{app_name}"
        display_name = app_conf.get("display_name", app_name)
        idp = _resolve_idp(
            app_name,
            app_conf.get("idp_metadata_url", ""),
            {
                "entityId": app_conf.get("idp_entity_id", ""),
                "sso_url": app_conf.get("idp_sso_url", ""),
                "sls_url": app_conf.get("idp_sls_url", ""),
                "x509cert": app_conf.get("idp_x509cert", ""),
            },
            logger,
        )
        sp_x509cert = app_conf.get("sp_x509cert", "") or _read_cert_file(os.path.join(cert_dir, f"{app_name}.crt"))
        sp_privatekey = app_conf.get("sp_privatekey", "") or _read_cert_file(os.path.join(cert_dir, f"{app_name}.key"))

    saml_settings = {
        "strict": _env_bool("SAML_STRICT", "false"),
        "debug": _env_bool("SAML_DEBUG", "true"),
        "sp": {
            "entityId": f"{base_url}/",
            "assertionConsumerService": {
                "url": f"{base_url}/saml/acs",
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST",
            },
            "singleLogoutService": {
                "url": f"{base_url}/saml/sls",
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "NameIDFormat": "urn:oasis:names:tc:SAML:2.0:nameid-format:persistent",
            "x509cert": sp_x509cert,
            "privateKey": sp_privatekey,
        },
        "idp": {
            "entityId": idp["entityId"],
            "singleSignOnService": {
                "url": idp["sso_url"],
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "singleLogoutService": {
                "url": idp["sls_url"],
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "x509cert": idp["x509cert"],
        },
        "security": _security_settings(),
    }

    return {"display_name": display_name, "saml": saml_settings}
