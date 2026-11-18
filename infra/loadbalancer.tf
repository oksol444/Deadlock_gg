# --- Application Load Balancer ------------------------------------------------------
# Jedyny element dostepny z internetu. Rozdziela ruch miedzy zdrowe serwery, konczy
# polaczenie TLS (certyfikat ACM) i przekazuje zadania do aplikacji po HTTP wewnatrz VPC.

resource "aws_lb" "main" {
  name               = "${local.name}-alb"
  load_balancer_type = "application"
  internal           = false
  security_groups    = [aws_security_group.alb.id]
  subnets            = aws_subnet.public[*].id

  drop_invalid_header_fields = true # odrzuca znieksztalcone naglowki (ochrona przed request smuggling)
  idle_timeout               = 60
  enable_deletion_protection = false # srodowisko studenckie: terraform destroy ma dzialac
}

resource "aws_lb_target_group" "app" {
  name        = "${local.name}-tg"
  vpc_id      = aws_vpc.main.id
  target_type = "instance"
  protocol    = "HTTP"
  port        = 8000

  # Wylaczany serwer dostaje 30 s na dokonczenie biezacych zadan.
  deregistration_delay = 30

  health_check {
    path                = "/health/" # 200 = aplikacja dziala i ma polaczenie z baza
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }
}

# HTTP:80 - przed wlaczeniem HTTPS przekazuje ruch do aplikacji (test), potem tylko przekierowuje.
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

# HTTPS:443 - powstaje w etapie 2 (enable_https = true), gdy certyfikat jest wystawiony.
resource "aws_lb_listener" "https" {
  count = local.https_active ? 1 : 0

  load_balancer_arn = aws_lb.main.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06" # tylko TLS 1.2 i 1.3
  certificate_arn   = aws_acm_certificate_validation.main[0].certificate_arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}

# --- Przekierowanie dodatkowych nazw na glowny adres --------------------------------------
# HTTP:80 i tak przekierowuje na HTTPS tej samej nazwy; tu HTTPS lashdiff.me / www -> aaa.

resource "aws_lb_listener_certificate" "redirect" {
  count = local.redirects_active ? 1 : 0

  listener_arn    = aws_lb_listener.https[0].arn
  certificate_arn = aws_acm_certificate_validation.redirect[0].certificate_arn # ALB wybiera certyfikat po nazwie (SNI)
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
