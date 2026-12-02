# Deadlock.gg - infrastruktura AWS jako kod (Terraform).
#
#   Internet --HTTPS--> ALB (certyfikat ACM) --HTTP:8000--> EC2 w Auto Scaling Group --> RDS PostgreSQL
#                                                            (Launch Template + wlasny AMI)   S3, SSM
#
# Uzycie:  terraform init  ->  terraform plan  ->  terraform apply      (usuwanie: terraform destroy)

terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Wspolny stan w S3 (szyfrowany, wersjonowany, z blokada) - korzysta z niego zespol i pipeline CI/CD.
  # Nazwa bucketu jest podawana przy init, bo zawiera numer konta:
  #   terraform init -backend-config=env/backend.hcl -backend-config="bucket=<bucket z infra/bootstrap>"
  # Bucket i role dla GitHub Actions tworzy jednorazowo konfiguracja infra/bootstrap.
  backend "s3" {}
}

provider "aws" {
  region  = var.region
  profile = var.aws_profile != "" ? var.aws_profile : null

  # Kazdy zasob dostaje te tagi - latwo znalezc i policzyc koszty calego srodowiska.
  default_tags {
    tags = {
      Project   = var.project
      ManagedBy = "terraform"
    }
  }
}

data "aws_caller_identity" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name = var.project

  # Dwie strefy dostepnosci (AZ): ALB wymaga min. 2, a awaria jednej nie wylacza strony.
  azs = slice(data.aws_availability_zones.available.names, 0, 2)

  has_domain   = var.domain_name != ""
  https_active = local.has_domain && var.enable_https

  # Sciezka parametrow jest na stale wpisana w deploy/load_ssm_env.py na serwerach.
  ssm_prefix = "/deadlock/"
}

locals {
  has_redirects    = local.has_domain && length(var.redirect_domains) > 0
  redirects_active = local.has_redirects && local.https_active && var.redirect_https
}
