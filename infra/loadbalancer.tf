# Application Load Balancer (TLS konczy sie tutaj)

resource "aws_lb" "main" {
  name               = "${local.name}-alb"
  load_balancer_type = "application"
  internal           = false
  security_groups    = [aws_security_group.alb.id]
  subnets            = aws_subnet.public[*].id

  drop_invalid_header_fields = true # ochrona przed request smuggling
  idle_timeout               = 60
  enable_deletion_protection = false

  access_logs {
    bucket  = aws_s3_bucket.logs.id
    prefix  = "alb"
    enabled = true
  }

  depends_on = [aws_s3_bucket_policy.logs]
}

resource "aws_lb_target_group" "app" {
  name        = "${local.name}-tg"
  vpc_id      = aws_vpc.main.id
  target_type = "instance"
  protocol    = "HTTP"
  port        = 8000

  deregistration_delay = 30

  health_check {
    path                = "/health/" # sprawdza tez polaczenie z baza
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }
}

# HTTP:80 - przekierowanie na HTTPS
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = local.https_active ? "redirect" : "forward"
    target_group_arn = local.https_active ? null : aws_lb_target_group.app.arn

    dynamic "redirect" {
      for_each = local.https_active ? [1] : []

      content {
        protocol    = "HTTPS"
        port        = "443"
        status_code = "HTTP_301"
      }
    }
  }
}

# HTTPS:443
resource "aws_lb_listener" "https" {
  count = local.https_active ? 1 : 0

  load_balancer_arn = aws_lb.main.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-Res-2021-06" # TLS 1.2 i 1.3, tylko szyfry AEAD
  certificate_arn   = aws_acm_certificate_validation.main[0].certificate_arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}

# Przekierowanie lashdiff.me i www na glowny adres

resource "aws_lb_listener_certificate" "redirect" {
  count = local.redirects_active ? 1 : 0

  listener_arn    = aws_lb_listener.https[0].arn
  certificate_arn = aws_acm_certificate_validation.redirect[0].certificate_arn # SNI
}

resource "aws_lb_listener_rule" "redirect" {
  count = local.redirects_active ? 1 : 0

  listener_arn = aws_lb_listener.https[0].arn
  priority     = 10

  condition {
    host_header {
      values = var.redirect_domains
    }
  }

  action {
    type = "redirect"

    redirect {
      host        = var.domain_name
      path        = "/#{path}"
      query       = "#{query}"
      protocol    = "HTTPS"
      port        = "443"
      status_code = "HTTP_301"
    }
  }

  depends_on = [aws_lb_listener_certificate.redirect]
}
