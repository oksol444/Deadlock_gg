# --- Launch Template --------------------------------------------------------------
# Przepis na serwer aplikacji: obraz AMI, typ instancji, zapora, rola IAM i skrypt startowy.

resource "aws_launch_template" "app" {
  name                   = "${local.name}-lt"
  description            = "Serwer aplikacji Deadlock.gg"
  image_id               = aws_ami_from_instance.app.id
  instance_type          = var.instance_type
  update_default_version = true

  iam_instance_profile {
    arn = aws_iam_instance_profile.app.arn
  }

  network_interfaces {
    associate_public_ip_address = true # tylko do ruchu wychodzacego; wejscie blokuje Security Group
    security_groups             = [aws_security_group.app.id]
    delete_on_termination       = true
  }

  metadata_options {
    http_tokens                 = "required" # IMDSv2 - ochrona danych logowania roli przed atakami SSRF
    http_endpoint               = "enabled"
    http_put_response_hop_limit = 1
  }

  monitoring {
    enabled = var.detailed_monitoring
  }

  # Skrypt startowy z repozytorium + skrot konfiguracji (zmiana ustawien w SSM => nowa wersja
  # szablonu => wymiana serwerow, zeby wczytaly nowe wartosci).
  user_data = base64encode("${replace(file("${path.module}/../deploy/user-data.sh"), "\r\n", "\n")}\n# config: ${local.config_hash}\n")

  tag_specifications {
    resource_type = "instance"
    tags          = { Name = "${local.name}-app" }
  }

  tag_specifications {
    resource_type = "volume"
    tags          = { Name = "${local.name}-app" }
  }
}

# --- Auto Scaling Group -----------------------------------------------------------
# Utrzymuje zadana liczbe zdrowych serwerow w dwoch strefach, wymienia niesprawne
# (wg health checkow load balancera) i skaluje liczbe instancji wg obciazenia CPU.

resource "aws_autoscaling_group" "app" {
  name                = "${local.name}-asg"
  min_size            = var.asg_min_size
  max_size            = var.asg_max_size
  desired_capacity    = var.asg_min_size
  vpc_zone_identifier = aws_subnet.public[*].id

  launch_template {
    id      = aws_launch_template.app.id
    version = aws_launch_template.app.latest_version
  }

  target_group_arns         = [aws_lb_target_group.app.arn]
  health_check_type         = "ELB" # niesprawna = nie odpowiada na /health/, a nie tylko "wylaczona"
  health_check_grace_period = 300
  default_instance_warmup   = 180

  # terraform apply konczy sie dopiero, gdy serwery odpowiadaja load balancerowi.
  wait_for_elb_capacity     = var.asg_min_size
  wait_for_capacity_timeout = "15m"

  # Nowy obraz lub konfiguracja: wymiana serwerow partiami, min. polowa caly czas obsluguje ruch.
  # Gdy nowe serwery nie przejda health checku, ASG sam wraca do poprzedniej wersji (auto_rollback).
  instance_refresh {
    strategy = "Rolling"
    preferences {
      min_healthy_percentage = 50
      auto_rollback          = true
    }
  }

  enabled_metrics = ["GroupInServiceInstances", "GroupDesiredCapacity", "GroupPendingInstances", "GroupTerminatingInstances"]

  tag {
    key                 = "Name"
    value               = "${local.name}-app"
    propagate_at_launch = false
  }

  lifecycle {
    ignore_changes = [desired_capacity] # liczba instancji nalezy do polityki skalowania
  }

  # Serwer przy starcie czyta konfiguracje z SSM i laczy sie z baza - musza juz istniec.
  depends_on = [
    aws_ssm_parameter.config,
    aws_ssm_parameter.django_secret_key,
    aws_ssm_parameter.db_password,
    aws_iam_role_policy.app,
    aws_iam_role_policy_attachment.app_ssm_core,
    aws_vpc_security_group_ingress_rule.db_from_app,
    aws_vpc_security_group_ingress_rule.app_from_alb,
    aws_vpc_security_group_egress_rule.alb_to_app,
    aws_vpc_security_group_egress_rule.app_out,
    aws_lb_listener.http,
  ]
}

# Skalowanie "target tracking": ASG sam dobiera liczbe instancji, zeby srednie CPU
# trzymalo sie celu (jak termostat).
resource "aws_autoscaling_policy" "cpu" {
  name                   = "${local.name}-cpu-target"
  autoscaling_group_name = aws_autoscaling_group.app.name
  policy_type            = "TargetTrackingScaling"

  target_tracking_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ASGAverageCPUUtilization"
    }
    target_value = var.asg_cpu_target
  }
}
