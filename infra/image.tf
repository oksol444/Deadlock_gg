# --- Obraz systemu (AMI) -----------------------------------------------------------
# "Golden AMI": jedna instancja pomocnicza instaluje system, Pythona, kod aplikacji i uslugi
# systemd (deploy/setup_instance.sh), po czym sama sie wylacza. Z jej dysku powstaje obraz,
# z ktorego Auto Scaling Group uruchamia identyczne serwery w ok. minute - bez instalowania
# czegokolwiek przy starcie. Obraz nie zawiera sekretow (te sa w SSM Parameter Store).
#
# Nowa wersja aplikacji: zmien app_version (np. "v2") -> terraform apply buduje nowy obraz
# i wymienia serwery po kolei, bez przerwy w dzialaniu strony.

# Aktualny oficjalny obraz Ubuntu 24.04 LTS (publikowany przez Canonical w SSM).
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

locals {
  raw_base = replace(replace(var.app_repo_url, "https://github.com/", "https://raw.githubusercontent.com/"), ".git", "")

  builder_user_data = <<-EOT
    #!/bin/bash
    # Budowa obrazu ${var.project} ${var.app_version}. Log: /var/log/deadlock-build.log
    exec > /var/log/deadlock-build.log 2>&1
    set -euo pipefail
    curl -fsSL --retry 5 --retry-delay 5 "${local.raw_base}/${var.app_branch}/deploy/setup_instance.sh" -o /tmp/setup_instance.sh
    REPO_URL="${var.app_repo_url}" BRANCH="${var.app_branch}" bash /tmp/setup_instance.sh
    cloud-init clean --logs || true
    # Wylaczenie = sygnal dla Terraform, ze instalacja sie udala i mozna robic obraz.
    # Przy bledzie skrypt konczy sie wczesniej, instancja zostaje wlaczona, a terraform apply
    # zglasza przekroczenie czasu (log do wgladu przez Session Manager).
    shutdown -h now
  EOT
}

resource "aws_instance" "builder" {
  ami                    = nonsensitive(data.aws_ssm_parameter.ubuntu.value)
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public[0].id
  vpc_security_group_ids = [aws_security_group.builder.id]
  iam_instance_profile   = aws_iam_instance_profile.app.name

  associate_public_ip_address          = true
  instance_initiated_shutdown_behavior = "stop"

  user_data                   = local.builder_user_data
  user_data_replace_on_change = true # zmiana wersji/galezi => nowa instancja => nowy obraz

  metadata_options {
    http_tokens   = "required" # IMDSv2
    http_endpoint = "enabled"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 8
    encrypted   = true
  }

  tags = { Name = "${local.name}-ami-builder-${var.app_version}" }

  lifecycle {
    # Nowsze wydanie Ubuntu nie przebudowuje obrazu samo z siebie - robi to tylko zmiana app_version.
    ignore_changes = [ami]
  }

  # Instancja potrzebuje dzialajacej trasy do internetu, zanim zacznie pobierac pakiety.
  depends_on = [aws_route_table_association.public, aws_vpc_security_group_egress_rule.builder_out]
}

# Czeka, az instancja budujaca skonczy instalacje i sie wylaczy (do ok. 20 minut).
resource "terraform_data" "builder_done" {
  triggers_replace = aws_instance.builder.id

  provisioner "local-exec" {
    command = "aws ec2 wait instance-stopped --instance-ids ${aws_instance.builder.id} --region ${var.region} --profile ${var.aws_profile} || aws ec2 wait instance-stopped --instance-ids ${aws_instance.builder.id} --region ${var.region} --profile ${var.aws_profile}"
  }
}

resource "aws_ami_from_instance" "app" {
  name               = "${local.name}-app-${var.app_version}-${trimprefix(aws_instance.builder.id, "i-")}"
  description        = "Deadlock.gg ${var.app_version} (${var.app_branch}) - Ubuntu 24.04, Gunicorn, systemd"
  source_instance_id = aws_instance.builder.id

  tags = { Name = "${local.name}-app-${var.app_version}" }

  depends_on = [terraform_data.builder_done]

  lifecycle {
    create_before_destroy = true # stary obraz znika dopiero, gdy nowy jest gotowy
  }
}
