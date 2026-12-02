# Obraz AMI z aplikacja. Nowa app_version = nowy obraz i wymiana serwerow.

# Ubuntu 24.04 LTS (Canonical)
data "aws_ssm_parameter" "ubuntu" {
  name = "/aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id"
}

# Kod aplikacji (git bundle z app_branch) przez S3 - repozytorium jest prywatne.

locals {
  bundle_key = "releases/app-${var.app_version}.bundle"
  # w CI profil jest pusty (rola przez OIDC)
  aws_cli_profile = var.aws_profile != "" ? "--profile ${var.aws_profile}" : ""
}

resource "terraform_data" "app_bundle" {
  triggers_replace = [var.app_version, var.app_branch]

  provisioner "local-exec" {
    # bez cudzyslowow (cmd w Windows) - sciezki bez spacji
    working_dir = "${path.module}/.."
    command     = "git bundle create infra/app-${var.app_version}.bundle ${var.app_branch} && aws s3 cp infra/app-${var.app_version}.bundle s3://${aws_s3_bucket.media.bucket}/${local.bundle_key} --only-show-errors --region ${var.region} ${local.aws_cli_profile}"
  }
}

locals {
  builder_user_data = <<-EOT
    #!/bin/bash
    # Budowa obrazu ${var.project} ${var.app_version}. Log: /var/log/deadlock-build.log
    exec > /var/log/deadlock-build.log 2>&1
    set -euo pipefail

    # Tymczasowe dane logowania roli IAM z metadanych instancji (IMDSv2).
    IMDS=http://169.254.169.254/latest
    for i in $(seq 1 30); do
      TOKEN=$(curl -fsS -X PUT $IMDS/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 600")         && ROLE=$(curl -fsS -H "X-aws-ec2-metadata-token: $TOKEN" $IMDS/meta-data/iam/security-credentials/)         && break
      sleep 5
    done
    CREDS=$(curl -fsS -H "X-aws-ec2-metadata-token: $TOKEN" $IMDS/meta-data/iam/security-credentials/$ROLE)
    read -r AK SK ST < <(python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["AccessKeyId"], d["SecretAccessKey"], d["Token"])' <<< "$CREDS")

    # Paczka z kodem z S3 (zapytanie podpisane SigV4 przez curl).
    curl -fsS --retry 10 --retry-all-errors --retry-delay 5 -o /tmp/app.bundle       --aws-sigv4 "aws:amz:${var.region}:s3" --user "$AK:$SK" -H "x-amz-security-token: $ST"       "https://${aws_s3_bucket.media.bucket}.s3.${var.region}.amazonaws.com/${local.bundle_key}"
    unset AK SK ST CREDS

    git clone -q --branch "${var.app_branch}" /tmp/app.bundle /tmp/src
    REPO_URL=/tmp/app.bundle BRANCH="${var.app_branch}" bash /tmp/src/deploy/setup_instance.sh
    rm -rf /tmp/src /tmp/app.bundle
    cloud-init clean --logs || true

    # wylaczenie = instalacja udana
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
  user_data_replace_on_change = true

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
    # obraz przebudowuje tylko nowa app_version
    ignore_changes       = [ami, associate_public_ip_address]
    replace_triggered_by = [terraform_data.app_bundle]
  }

  depends_on = [
    aws_route_table_association.public,
    aws_vpc_security_group_egress_rule.builder_out,
    aws_iam_role_policy.app,
    terraform_data.app_bundle,
  ]
}

# Czeka na wylaczenie instancji budujacej
resource "terraform_data" "builder_done" {
  triggers_replace = aws_instance.builder.id

  provisioner "local-exec" {
    command = "aws ec2 wait instance-stopped --instance-ids ${aws_instance.builder.id} --region ${var.region} ${local.aws_cli_profile} || aws ec2 wait instance-stopped --instance-ids ${aws_instance.builder.id} --region ${var.region} ${local.aws_cli_profile}"
  }
}

resource "aws_ami_from_instance" "app" {
  name               = "${local.name}-app-${var.app_version}-${trimprefix(aws_instance.builder.id, "i-")}"
  description        = "Deadlock.gg ${var.app_version} (${var.app_branch}) - Ubuntu 24.04, Gunicorn, systemd"
  source_instance_id = aws_instance.builder.id

  tags = { Name = "${local.name}-app-${var.app_version}" }

  depends_on = [terraform_data.builder_done]

  lifecycle {
    create_before_destroy = true
  }
}
