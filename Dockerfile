FROM ghcr.io/identicum/python-flask:latest

RUN apk add --no-cache --virtual .build-deps build-base libxml2-dev libxslt-dev xmlsec-dev libffi-dev pkgconfig openssl-dev

COPY requirements.txt requirements.txt
RUN python3 -m pip install --no-cache-dir -r requirements.txt && \
    apk del .build-deps && \
    apk add --no-cache libxml2 libxslt xmlsec

COPY ./app/ /app

# sherpa's Logger writes to a file, not stdout; symlink it like the base image
# does for /tmp/python-flask.log so `docker logs` actually shows our log lines.
RUN ln -sf /dev/stdout /tmp/saml-demoapp-flask.log

ENV LOG_LEVEL=DEBUG \
    DEMOAPP_MODE=single \
    DEMOAPP_APP_NAME=demoapp \
    DEMOAPP_DISPLAY_NAME=demoapp \
    DEMOAPP_CONF_DIR=/var/saml-demoapp/conf \
    DEMOAPP_CERT_DIR=/var/saml-demoapp/cert \
    DEMOAPP_BASE_URL="" \
    FLASK_SECRET_KEY="" \
    SAML_STRICT=false \
    SAML_DEBUG=true \
    SAML_SP_BASE_URL="" \
    SAML_SP_X509CERT="" \
    SAML_SP_PRIVATEKEY="" \
    SAML_IDP_METADATA_URL="" \
    SAML_IDP_ENTITY_ID="" \
    SAML_IDP_SSO_URL="" \
    SAML_IDP_SLS_URL="" \
    SAML_IDP_X509CERT="" \
    SAML_SECURITY_AUTHN_REQUESTS_SIGNED=false \
    SAML_SECURITY_LOGOUT_REQUEST_SIGNED=false \
    SAML_SECURITY_LOGOUT_RESPONSE_SIGNED=false \
    SAML_SECURITY_WANT_MESSAGES_SIGNED=false \
    SAML_SECURITY_WANT_ASSERTIONS_SIGNED=false \
    SAML_SECURITY_WANT_ASSERTIONS_ENCRYPTED=false \
    SAML_SECURITY_WANT_NAMEID_ENCRYPTED=false \
    SAML_SECURITY_SIGNATURE_ALGORITHM="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256" \
    SAML_SECURITY_DIGEST_ALGORITHM="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
