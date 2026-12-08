# AWS WAF na load balancerze (regionalny, eu-north-1). Chroni ruch bezposredni i ruch z CloudFront.
# Wlaczany tylko na czas prezentacji: enable_waf = true.

locals {
  waf_active = var.enable_waf
}

# Adresy wykryte przez IDS (ids.tf); zawartosc zmienia funkcja Lambda.
resource "aws_wafv2_ip_set" "blocked" {
  count = local.waf_active ? 1 : 0

  name               = "${local.name}-zablokowane-ip"
  description        = "Adresy IP wykryte przez IDS (skanowanie portow)."
  scope              = "REGIONAL"
  ip_address_version = "IPV4"
  addresses          = []

  lifecycle {
    ignore_changes = [addresses]
  }
}

resource "aws_wafv2_web_acl" "main" {
  count = local.waf_active ? 1 : 0

  name        = "${local.name}-waf"
  description = "Ochrona aplikacji Deadlock.gg"
  scope       = "REGIONAL"

  default_action {
    allow {}
  }

  rule {
    name     = "zablokowane-ip-z-ids"
    priority = 0
    action {
      block {}
    }
    statement {
      ip_set_reference_statement {
        arn = aws_wafv2_ip_set.blocked[0].arn
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "zablokowane-ip-z-ids"
      sampled_requests_enabled   = true
    }
  }

  # brute force: 20 zadan na minute do logowania i rejestracji z jednego IP
  rule {
    name     = "limit-logowania"
    priority = 1
    action {
      block {}
    }
    statement {
      rate_based_statement {
        limit                 = 20
        evaluation_window_sec = 60
        aggregate_key_type    = "IP"
        scope_down_statement {
          or_statement {
            statement {
              byte_match_statement {
                search_string         = "/login/"
                positional_constraint = "STARTS_WITH"
                field_to_match {
                  uri_path {}
                }
                text_transformation {
                  priority = 0
                  type     = "LOWERCASE"
                }
              }
            }
            statement {
              byte_match_statement {
                search_string         = "/register/"
                positional_constraint = "STARTS_WITH"
                field_to_match {
                  uri_path {}
                }
                text_transformation {
                  priority = 0
                  type     = "LOWERCASE"
                }
              }
            }
          }
        }
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "limit-logowania"
      sampled_requests_enabled   = true
    }
  }

  # zalew zadan HTTP (DDoS w warstwie 7)
  rule {
    name     = "limit-ogolny"
    priority = 2
    action {
      block {}
    }
    statement {
      rate_based_statement {
        limit                 = 1000
        evaluation_window_sec = 300
        aggregate_key_type    = "IP"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "limit-ogolny"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "reputacja-ip"
    priority = 3
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesAmazonIpReputationList"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "reputacja-ip"
      sampled_requests_enabled   = true
    }
  }

  # OWASP Top 10: XSS, LFI, RFI, SSRF itd.
  rule {
    name     = "owasp-podstawowe"
    priority = 4
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesCommonRuleSet"

        # przesylanie zdjec na forum (multipart > 8 KB) - tylko liczenie
        rule_action_override {
          name = "SizeRestrictions_BODY"
          action_to_use {
            count {}
          }
        }
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "owasp-podstawowe"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "znane-zle-dane"
    priority = 5
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "znane-zle-dane"
      sampled_requests_enabled   = true
    }
  }

  rule {
    name     = "sql-injection"
    priority = 6
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        vendor_name = "AWS"
        name        = "AWSManagedRulesSQLiRuleSet"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "sql-injection"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "${local.name}-waf"
    sampled_requests_enabled   = true
  }
}

resource "aws_wafv2_web_acl_association" "alb" {
  count = local.waf_active ? 1 : 0

  resource_arn = aws_lb.main.arn
  web_acl_arn  = aws_wafv2_web_acl.main[0].arn
}
