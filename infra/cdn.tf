# CDN: CloudFront przed strona. Adres *.cloudfront.net, zrodlo = domena strony (HTTPS do ALB).
# Pliki /static/* z pamieci podrecznej, strony dynamiczne bez cache.

locals {
  cdn_active = local.https_active && var.enable_cdn
}

resource "random_password" "cdn_origin_secret" {
  count   = local.cdn_active ? 1 : 0
  length  = 48
  special = false
}

data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_cache_policy" "disabled" {
  name = "Managed-CachingDisabled"
}

# wszystkie naglowki, ciasteczka i parametry poza Host (Host = domena strony, zgodna z certyfikatem ALB)
data "aws_cloudfront_origin_request_policy" "all_except_host" {
  name = "Managed-AllViewerExceptHostHeader"
}

resource "aws_cloudfront_distribution" "main" {
  count = local.cdn_active ? 1 : 0

  enabled         = true
  comment         = "${local.name}: CDN przed ${var.domain_name}"
  price_class     = "PriceClass_100" # Europa i Ameryka Polnocna
  http_version    = "http2and3"
  is_ipv6_enabled = true

  origin {
    origin_id   = "alb"
    domain_name = var.domain_name

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }

    # aplikacja rozpoznaje ruch z CloudFront (prawdziwy IP klienta w X-Forwarded-For)
    custom_header {
      name  = "X-Origin-Verify"
      value = random_password.cdn_origin_secret[0].result
    }
  }

  default_cache_behavior {
    target_origin_id         = "alb"
    viewer_protocol_policy   = "redirect-to-https"
    allowed_methods          = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods           = ["GET", "HEAD"]
    cache_policy_id          = data.aws_cloudfront_cache_policy.disabled.id
    origin_request_policy_id = data.aws_cloudfront_origin_request_policy.all_except_host.id
    compress                 = true
  }

  ordered_cache_behavior {
    path_pattern           = "/static/*"
    target_origin_id       = "alb"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = data.aws_cloudfront_cache_policy.optimized.id
    compress               = true
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true # adres *.cloudfront.net
  }
}

resource "aws_ssm_parameter" "cdn_origin_secret" {
  count = local.cdn_active ? 1 : 0

  name  = "${local.ssm_prefix}DJANGO_CDN_ORIGIN_SECRET"
  type  = "SecureString"
  value = random_password.cdn_origin_secret[0].result
}
