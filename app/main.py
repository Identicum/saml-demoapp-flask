import glob
import json
import os
from xml.dom import minidom

from cachelib.file import FileSystemCache
from flask import Blueprint, Flask, Response, redirect, render_template, request, session, url_for
from flask_session import Session
from onelogin.saml2.auth import OneLogin_Saml2_Auth
from onelogin.saml2.errors import OneLogin_Saml2_Error
from onelogin.saml2.settings import OneLogin_Saml2_Settings
from sherpa.utils.basics import Logger

from saml_settings import build_settings

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]

# The full assertion XML + raw base64 SAMLResponse we keep in session (for the
# attrs page) routinely exceeds the ~4KB browser cookie limit, so sessions must
# be stored server-side rather than in Flask's default signed cookie.
app.config["SESSION_TYPE"] = "cachelib"
app.config["SESSION_CACHELIB"] = FileSystemCache(cache_dir="/tmp/flask_session", threshold=500)
app.config["SESSION_PERMANENT"] = False
Session(app)

log_level = os.environ.get("LOG_LEVEL", "")
logger = Logger("saml-demoapp-flask", log_level=log_level, log_path="/tmp/saml-demoapp-flask.log", stdout=False)

DEMOAPP_MODE = os.environ.get("DEMOAPP_MODE", "single")
DEMOAPP_CONF_DIR = os.environ.get("DEMOAPP_CONF_DIR", "/var/saml-demoapp/conf")


def prepare_flask_request(flask_request):
    return {
        "https": "on" if flask_request.scheme == "https" else "off",
        "http_host": flask_request.host,
        "script_name": flask_request.path,
        "get_data": flask_request.args.copy(),
        "post_data": flask_request.form.copy(),
    }


def log_app_settings(app_name, settings):
    sp = settings["saml"]["sp"]
    idp = settings["saml"]["idp"]
    security = settings["saml"]["security"]
    logger.info("[{}] display_name='{}'", app_name, settings["display_name"])
    logger.info("[{}] sp.entityId='{}'", app_name, sp["entityId"])
    logger.info("[{}] sp.assertionConsumerService.url='{}'", app_name, sp["assertionConsumerService"]["url"])
    logger.info("[{}] sp.singleLogoutService.url='{}'", app_name, sp["singleLogoutService"]["url"])
    logger.info("[{}] sp.x509cert_set={} sp.privateKey_set={}", app_name, bool(sp["x509cert"]), bool(sp["privateKey"]))
    logger.info("[{}] idp.entityId='{}'", app_name, idp["entityId"])
    logger.info("[{}] idp.singleSignOnService.url='{}'", app_name, idp["singleSignOnService"]["url"])
    logger.info("[{}] idp.singleLogoutService.url='{}'", app_name, idp["singleLogoutService"]["url"])
    logger.info("[{}] idp.x509cert_set={}", app_name, bool(idp["x509cert"]))
    logger.info("[{}] security={}", app_name, security)

    try:
        OneLogin_Saml2_Settings(settings["saml"])
    except OneLogin_Saml2_Error as e:
        logger.error("[{}] INVALID SAML SETTINGS, requests to this app will fail: {}", app_name, e)


def blueprint_name_for(app_name):
    """
    Flask blueprint names may not contain dots, but app names (conf file names)
    may, e.g. 'my.app.json'. Use a dot-free, unique name for the blueprint
    (only used internally for url_for endpoints); the URL prefix and session
    keys keep the original app name.
    """
    base = app_name.replace(".", "_")
    name = base
    suffix = 2
    while name in app.blueprints:
        name = f"{base}_{suffix}"
        suffix += 1
    return name


def register_app(app_name, settings, url_prefix):
    bp_name = blueprint_name_for(app_name)
    bp = Blueprint(bp_name, __name__, url_prefix=url_prefix)
    display_name = settings["display_name"]
    session_prefix = f"{app_name}:"

    def session_get(key, default=None):
        return session.get(session_prefix + key, default)

    def session_clear():
        for key in [k for k in session.keys() if k.startswith(session_prefix)]:
            session.pop(key)

    @bp.route("/")
    def index():
        if session_get("name_id"):
            return redirect(url_for(f"{bp_name}.attrs"))
        return render_template("index.html", app_name=display_name, login_url=url_for(f"{bp_name}.login"))

    @bp.route("/saml/login")
    def login():
        auth = OneLogin_Saml2_Auth(prepare_flask_request(request), old_settings=settings["saml"])
        redirect_url = auth.login(return_to=url_for(f"{bp_name}.attrs", _external=True))
        logger.debug("[{}] SAMLRequest (AuthnRequest) sent to the IdP:\n{}", app_name, auth.get_last_request_xml())
        return redirect(redirect_url)

    @bp.route("/saml/acs", methods=["POST"])
    def acs():
        auth = OneLogin_Saml2_Auth(prepare_flask_request(request), old_settings=settings["saml"])
        auth.process_response()
        logger.debug(
            "[{}] SAMLResponse received from the IdP:\n{}",
            app_name,
            auth.get_last_response_xml(pretty_print_if_possible=True),
        )
        errors = auth.get_errors()
        if errors:
            logger.error("ACS errors for '{}': {} ({})", app_name, errors, auth.get_last_error_reason())
            return Response(f"<h3>Not authenticated</h3><p>{', '.join(errors)}</p><p>{auth.get_last_error_reason() or ''}</p>", status=401)
        session[session_prefix + "name_id"] = auth.get_nameid()
        session[session_prefix + "name_id_format"] = auth.get_nameid_format()
        session[session_prefix + "session_index"] = auth.get_session_index()
        session[session_prefix + "attributes"] = auth.get_attributes()
        session[session_prefix + "assertion_xml"] = auth.get_last_response_xml()
        session[session_prefix + "assertion_b64"] = request.form.get("SAMLResponse", "")
        relay_state = request.form.get("RelayState")
        if relay_state and relay_state != request.url:
            return redirect(relay_state)
        return redirect(url_for(f"{bp_name}.attrs"))

    @bp.route("/saml/attrs")
    def attrs():
        if not session_get("name_id"):
            return redirect(url_for(f"{bp_name}.index"))
        assertion_dom = minidom.parseString(session_get("assertion_xml"))
        friendly_names = {
            attr.getAttribute("Name"): attr.getAttribute("FriendlyName")
            for attr in assertion_dom.getElementsByTagNameNS("urn:oasis:names:tc:SAML:2.0:assertion", "Attribute")
        }
        assertion_xml = assertion_dom.toprettyxml(indent="  ")
        return render_template(
            "attrs.html",
            app_name=display_name,
            name_id=session_get("name_id"),
            name_id_format=session_get("name_id_format"),
            attributes=session_get("attributes"),
            friendly_names=friendly_names,
            assertion_xml=assertion_xml,
            assertion_b64=session_get("assertion_b64"),
            logout_url=url_for(f"{bp_name}.logout"),
        )

    @bp.route("/saml/logout")
    def logout():
        auth = OneLogin_Saml2_Auth(prepare_flask_request(request), old_settings=settings["saml"])
        name_id = session_get("name_id")
        name_id_format = session_get("name_id_format")
        session_index = session_get("session_index")
        session_clear()
        return redirect(
            auth.logout(
                name_id=name_id,
                session_index=session_index,
                name_id_format=name_id_format,
                return_to=url_for(f"{bp_name}.index", _external=True),
            )
        )

    @bp.route("/saml/sls", methods=["GET", "POST"])
    def sls():
        auth = OneLogin_Saml2_Auth(prepare_flask_request(request), old_settings=settings["saml"])
        auth.process_slo(delete_session_cb=session_clear)
        errors = auth.get_errors()
        return render_template("logout.html", app_name=display_name, errors=errors, login_url=url_for(f"{bp_name}.index"))

    @bp.route("/saml/metadata")
    def metadata():
        auth = OneLogin_Saml2_Auth(prepare_flask_request(request), old_settings=settings["saml"])
        sp_settings = auth.get_settings()
        metadata_xml = sp_settings.get_sp_metadata()
        metadata_errors = sp_settings.validate_metadata(metadata_xml)
        if metadata_errors:
            return Response(", ".join(metadata_errors), status=500)
        return Response(metadata_xml, mimetype="text/xml")

    app.register_blueprint(bp)


logger.info("saml-demoapp-flask starting in DEMOAPP_MODE='{}'", DEMOAPP_MODE)

if DEMOAPP_MODE == "multi":
    registered_apps = []
    conf_files = []
    if not os.environ.get("DEMOAPP_BASE_URL", "").strip():
        logger.warn(
            "DEMOAPP_MODE=multi but DEMOAPP_BASE_URL is not set; no demo apps will be loaded. "
            "Set DEMOAPP_BASE_URL to the URL the browser uses to reach this container (e.g. http://demoapps) and restart."
        )
    else:
        conf_files = sorted(glob.glob(os.path.join(DEMOAPP_CONF_DIR, "*.json")))
        logger.info("Loading multi-mode conf files from '{}': {}", DEMOAPP_CONF_DIR, conf_files)
        if not conf_files:
            logger.warn("DEMOAPP_MODE=multi but no .json files found in {}", DEMOAPP_CONF_DIR)
    for conf_file in conf_files:
        conf_app_name = os.path.splitext(os.path.basename(conf_file))[0]
        with open(conf_file) as f:
            app_conf = json.load(f)
        app_settings = build_settings(conf_app_name, app_conf, logger)
        log_app_settings(conf_app_name, app_settings)
        register_app(conf_app_name, app_settings, url_prefix=f"/{conf_app_name}")
        registered_apps.append({"display_name": app_settings["display_name"], "url": f"/{conf_app_name}/"})
        logger.info("Registered demo app '{}' at /{}", conf_app_name, conf_app_name)

    @app.route("/")
    def multi_index():
        return render_template("multi_index.html", apps=registered_apps)

elif DEMOAPP_MODE == "single":
    single_app_name = os.environ.get("DEMOAPP_APP_NAME", "demoapp")
    single_settings = build_settings(single_app_name, None, logger)
    log_app_settings(single_app_name, single_settings)
    register_app(single_app_name, single_settings, url_prefix="")
    logger.info("Registered single demo app '{}' at /", single_app_name)
else:
    raise ValueError(f"Unknown DEMOAPP_MODE '{DEMOAPP_MODE}', expected 'single' or 'multi'")


@app.route("/health")
def health():
    return "OK"


if __name__ == "__main__":
    app.run()
