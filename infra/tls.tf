# --- Certyfikat SSL/TLS: AWS Certificate Manager (ACM) ---------------------------------
# Darmowy certyfikat instalowany na load balancerze - na serwerach aplikacji nie ma ani
# certyfikatu, ani klucza prywatnego. ACM odnawia go sam, dopoki istnieje rekord DNS walidacji.
#
# Domena jest u zewnetrznego rejestratora, wiec rekordy DNS dodaje sie recznie:
#   etap 1 (enable_https = false): terraform apply zamawia certyfikat i wypisuje rekord CNAME
#                                  do dodania w panelu DNS (output: dns_records_to_create),
#   etap 2 (enable_https = true):  terraform apply czeka na wystawienie certyfikatu,
#                                  dodaje listener HTTPS i przekierowanie z HTTP.

resource "aws_acm_certificate" "main" {
  count = local.has_domain ? 1 : 0

  domain_name       = var.domain_name
  validation_method = "DNS"

  tags = { Name = var.domain_name }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_acm_certificate_validation" "main" {
  count = local.https_active ? 1 : 0

  certificate_arn = aws_acm_certificate.main[0].arn

  timeouts {
    create = "30m"
  }
}

# Osobny certyfikat dla nazw przekierowywanych (np. lashdiff.me, www.lashdiff.me) - dodanie
# go nie zmienia glownego certyfikatu ani jego rekordu walidacji.
resource "aws_acm_certificate" "redirect" {
  count = local.has_redirects ? 1 : 0

  domain_name               = var.redirect_domains[0]
  subject_alternative_names = slice(var.redirect_domains, 1, length(var.redirect_domains))
  validation_method         = "DNS"

  tags = { Name = "${local.name}-redirect" }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_acm_certificate_validation" "redirect" {
  count = local.redirects_active ? 1 : 0

  certificate_arn = aws_acm_certificate.redirect[0].arn

  timeouts {
    create = "30m"
  }
}
