# Deadlock.gg na AWS: ALB (ACM) -> EC2 w Auto Scaling Group -> RDS PostgreSQL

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
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
  }

  # terraform init -backend-config=env/backend.hcl -backend-config="bucket=<bucket z infra/bootstrap>"
  backend "s3" {}
}

provider "aws" {
  region  = var.region
  profile = var.aws_profile != "" ? var.aws_profile : null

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

  # ALB wymaga min. 2 stref
  azs = slice(data.aws_availability_zones.available.names, 0, 2)

  has_domain   = var.domain_name != ""
  https_active = local.has_domain && var.enable_https

  # jak w deploy/load_ssm_env.py
  ssm_prefix = "/deadlock/"
}

locals {
  has_redirects    = local.has_domain && length(var.redirect_domains) > 0
  redirects_active = local.has_redirects && local.https_active && var.redirect_https
}
