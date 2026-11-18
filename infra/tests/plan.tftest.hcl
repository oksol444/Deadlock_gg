# Testy logiki konfiguracji bez konta AWS (podstawiony dostawca).  Uruchomienie: terraform test

mock_provider "aws" {
  override_data {
    target = data.aws_availability_zones.available
    values = { names = ["eu-north-1a", "eu-north-1b", "eu-north-1c"] }
  }
  override_data {
    target = data.aws_caller_identity.current
    values = { account_id = "111122223333" }
  }
  override_data {
    target = data.aws_iam_policy_document.ec2_assume
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_iam_policy_document.app
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "random" {}

# Wartosci domyslne testow - niezalezne od lokalnego terraform.tfvars.
variables {
  domain_name        = ""
  enable_https       = false
  budget_alert_email = ""
  redirect_domains   = []
  redirect_https     = false
  email_host         = ""
  email_user         = ""
  email_password     = ""
}

run "bez_domeny_samo_http" {
  command = plan

  assert {
    condition     = length(aws_acm_certificate.main) == 0 && length(aws_lb_listener.https) == 0
    error_message = "Bez domeny nie powinno byc certyfikatu ani listenera HTTPS."
  }
  assert {
    condition     = aws_lb_listener.http.default_action[0].type == "forward"
    error_message = "Bez HTTPS listener HTTP ma przekazywac ruch do aplikacji."
  }
  assert {
    condition     = !contains(keys(aws_ssm_parameter.config), "DJANGO_CSRF_TRUSTED_ORIGINS")
    error_message = "Parametr CSRF powstaje tylko, gdy jest domena."
  }
  assert {
    condition     = length(aws_subnet.public) == 2 && length(aws_subnet.private) == 2
    error_message = "Oczekiwane 2 podsieci publiczne i 2 prywatne."
  }
  assert {
    condition     = aws_db_instance.main.publicly_accessible == false && aws_db_instance.main.storage_encrypted
    error_message = "Baza musi byc prywatna i szyfrowana."
  }
}

run "etap_1_domena_certyfikat_zamowiony" {
  command = plan

  variables {
    domain_name  = "aaa.example.pl"
    enable_https = false
  }

  assert {
    condition     = length(aws_acm_certificate.main) == 1 && length(aws_acm_certificate_validation.main) == 0
    error_message = "Etap 1: certyfikat zamowiony, ale bez czekania na walidacje."
  }
  assert {
    condition     = length(aws_lb_listener.https) == 0 && aws_lb_listener.http.default_action[0].type == "forward"
    error_message = "Etap 1: jeszcze bez HTTPS."
  }
  assert {
    condition     = aws_ssm_parameter.config["DJANGO_CSRF_TRUSTED_ORIGINS"].value == "https://aaa.example.pl"
    error_message = "Zly parametr CSRF_TRUSTED_ORIGINS."
  }
}

run "etap_2_https_wlaczony" {
  command = plan

  variables {
    domain_name  = "aaa.example.pl"
    enable_https = true
  }

  assert {
    condition     = length(aws_lb_listener.https) == 1 && aws_lb_listener.https[0].port == 443
    error_message = "Etap 2: brak listenera HTTPS:443."
  }
  assert {
    condition     = aws_lb_listener.http.default_action[0].type == "redirect" && aws_lb_listener.http.default_action[0].redirect[0].status_code == "HTTP_301"
    error_message = "Etap 2: HTTP ma przekierowywac (301) na HTTPS."
  }
  assert {
    condition     = output.site_url == "https://aaa.example.pl"
    error_message = "Adres strony powinien byc domena po HTTPS."
  }
}

run "skalowanie_i_bezpieczenstwo" {
  command = plan

  assert {
    condition     = aws_autoscaling_group.app.min_size == 2 && aws_autoscaling_group.app.max_size == 4 && aws_autoscaling_group.app.health_check_type == "ELB"
    error_message = "ASG: 2-4 instancje, health check z load balancera."
  }
  assert {
    condition     = aws_launch_template.app.metadata_options[0].http_tokens == "required"
    error_message = "Launch Template musi wymuszac IMDSv2."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.app_from_alb.from_port == 8000 && aws_vpc_security_group_ingress_rule.app_from_alb.cidr_ipv4 == null
    error_message = "Aplikacja ma przyjmowac ruch tylko z Security Group load balancera."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.db_from_app.from_port == 5432 && aws_vpc_security_group_ingress_rule.db_from_app.cidr_ipv4 == null
    error_message = "Baza ma przyjmowac ruch tylko z Security Group aplikacji."
  }
}

run "kod_z_paczki_s3" {
  command = plan

  assert {
    condition     = local.bundle_key == "releases/app-${var.app_version}.bundle"
    error_message = "Zla sciezka paczki z kodem w S3."
  }
  assert {
    condition     = strcontains(aws_instance.builder.user_data, "--aws-sigv4") && !strcontains(aws_instance.builder.user_data, "githubusercontent")
    error_message = "Instancja budujaca ma pobierac kod z S3 (podpis SigV4), a nie z GitHuba."
  }
}

run "przekierowanie_domeny_glownej" {
  command = plan

  variables {
    domain_name      = "aaa.example.pl"
    enable_https     = true
    redirect_domains = ["example.pl", "www.example.pl"]
    redirect_https   = true
  }

  assert {
    condition     = aws_acm_certificate.redirect[0].domain_name == "example.pl" && contains(aws_acm_certificate.redirect[0].subject_alternative_names, "www.example.pl")
    error_message = "Certyfikat przekierowania ma obejmowac domene i www."
  }
  assert {
    condition     = aws_lb_listener_rule.redirect[0].action[0].redirect[0].host == "aaa.example.pl" && aws_lb_listener_rule.redirect[0].action[0].redirect[0].status_code == "HTTP_301"
    error_message = "Regula ma przekierowywac 301 na glowna domene."
  }
}

run "email_smtp" {
  command = plan

  variables {
    domain_name    = "aaa.example.pl"
    email_host     = "smtp.example.com"
    email_user     = "smtp-user"
    email_password = "tajne"
  }

  assert {
    condition     = aws_ssm_parameter.config["EMAIL_HOST"].value == "smtp.example.com" && aws_ssm_parameter.config["DJANGO_DEFAULT_FROM_EMAIL"].value == "Deadlock.gg <no-reply@aaa.example.pl>"
    error_message = "Konfiguracja SMTP ma trafic do SSM."
  }
  assert {
    condition     = aws_ssm_parameter.email_password[0].type == "SecureString"
    error_message = "Haslo SMTP ma byc zaszyfrowane (SecureString)."
  }
}
