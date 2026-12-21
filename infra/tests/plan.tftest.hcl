# terraform test (bez konta AWS)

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
  override_data {
    target = data.aws_iam_policy_document.flow_assume
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_iam_policy_document.lambda_assume
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_iam_policy_document.flow
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_iam_policy_document.logs_bucket
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_iam_policy_document.media_tls_only
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
  override_data {
    target = data.aws_iam_policy_document.ids
    values = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

mock_provider "random" {}

mock_provider "archive" {}

# niezalezne od terraform.tfvars
variables {
  domain_name        = ""
  enable_https       = false
  budget_alert_email = ""
  redirect_domains   = []
  redirect_https     = false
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

run "zabezpieczenia_na_prezentacje" {
  command = plan

  variables {
    domain_name  = "aaa.example.pl"
    enable_https = true
    enable_waf   = true
    enable_ids   = true
    hsts_seconds = 86400
  }

  assert {
    condition     = length(aws_cloudfront_distribution.main) == 1 && length(aws_ssm_parameter.cdn_origin_secret) == 1
    error_message = "CDN z naglowkiem X-Origin-Verify powinien powstac przy HTTPS."
  }
  assert {
    condition     = length(aws_wafv2_web_acl_association.alb) == 1 && aws_wafv2_web_acl.main[0].scope == "REGIONAL"
    error_message = "Regionalny WAF powinien byc przypiety do ALB."
  }
  assert {
    condition     = aws_flow_log.vpc[0].traffic_type == "REJECT" && aws_lambda_function.ids[0].environment[0].variables["IP_SET_NAME"] != ""
    error_message = "IDS ma czytac odrzucone polaczenia i zasilac liste blokad WAF."
  }
  assert {
    condition     = aws_ssm_parameter.config["DJANGO_HSTS_SECONDS"].value == "86400"
    error_message = "Zly parametr HSTS."
  }
}

run "bez_waf_i_ids_domyslnie" {
  command = plan

  variables {
    domain_name  = "aaa.example.pl"
    enable_https = true
  }

  assert {
    condition     = length(aws_wafv2_web_acl.main) == 0 && length(aws_flow_log.vpc) == 0 && length(aws_lambda_function.ids) == 0
    error_message = "Platne WAF i IDS sa domyslnie wylaczone."
  }
}

run "benchmark_cis_aws" {
  command = plan

  variables {
    domain_name            = "aaa.example.pl"
    enable_https           = true
    db_deletion_protection = true
  }

  assert {
    condition     = aws_cloudtrail.main.is_multi_region_trail && aws_cloudtrail.main.enable_log_file_validation
    error_message = "CIS 4.1: CloudTrail we wszystkich regionach, z kontrola integralnosci logow."
  }
  assert {
    condition     = aws_flow_log.audit.traffic_type == "REJECT" && aws_lb.main.access_logs[0].enabled
    error_message = "CIS 4.7, 4.10: Flow Logs i dziennik dostepu ALB musza byc wlaczone."
  }
  assert {
    condition     = aws_ebs_encryption_by_default.main.enabled && aws_s3_account_public_access_block.main.restrict_public_buckets
    error_message = "CIS 6.1.1, 3.1.4: szyfrowanie EBS i blokada publicznego S3 na poziomie konta."
  }
  assert {
    condition = alltrue([for port in [22, 3389] : anytrue([
      for r in aws_default_network_acl.public.ingress : r.action == "deny" && r.from_port == port && r.cidr_block == "0.0.0.0/0"
    ])])
    error_message = "CIS 6.2: NACL ma blokowac SSH i RDP z internetu."
  }
  assert {
    condition     = aws_db_instance.main.deletion_protection && contains([for p in aws_db_parameter_group.main.parameter : "${p.name}=${p.value}"], "rds.accepted_password_auth_method=scram")
    error_message = "Baza: ochrona przed usunieciem i logowanie tylko SCRAM."
  }
  assert {
    condition     = strcontains(aws_lb_listener.https[0].ssl_policy, "TLS13-1-2-Res")
    error_message = "ALB ma przyjmowac tylko TLS 1.2/1.3 z szyframi AEAD."
  }
}
