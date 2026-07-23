resource "keycloak_saml_client" "demoapp1" {
  realm_id                        = keycloak_realm.realm.id
  name                             = "demoapp1"
  client_id                       = "http://demoapp1/"
  valid_redirect_uris             = [ "http://demoapp1/saml/acs" ]
  client_signature_required       = false
  sign_documents                  = false
  sign_assertions                 = true
  encrypt_assertions              = false
  force_name_id_format            = true
  name_id_format                  = "persistent"
  full_scope_allowed              = false

  # python3-saml's process_slo() only supports HTTP-Redirect binding, not POST
  logout_service_redirect_binding_url = "http://demoapp1/saml/sls"
}

resource "keycloak_saml_client_default_scopes" "demoapp1" {
  realm_id       = keycloak_realm.realm.id
  client_id      = keycloak_saml_client.demoapp1.id
  default_scopes = [ keycloak_saml_client_scope.demo_scope.name ]
}
