# Jednorazowe przygotowanie konta AWS pod pipeline CI/CD (uruchamiane recznie, lokalnie):
#   * bucket S3 na wspolny stan Terraform (szyfrowany, wersjonowany, bez dostepu publicznego),
#   * dostawca tozsamosci OIDC GitHuba i rola IAM, ktora przyjmuje tylko workflow z galezi main
#     repozytorium var.github_repo - zadnych stalych kluczy dostepu w GitHubie.
#
# Uzycie:  cd infra/bootstrap && terraform init && terraform apply
# Stan tej konfiguracji jest lokalny (maly, bez sekretow; *.tfstate jest w .gitignore).

terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "region" {
  type    = string
  default = "eu-north-1"
}

variable "aws_profile" {
  type    = string
  default = "deadlock"
}

variable "github_repo" {
  description = "Repozytorium GitHub w postaci wlasciciel/nazwa."
  type        = string
  default     = "Endu-12/Deadlock_gg"
}

variable "project" {
  type    = string
  default = "deadlock"
}

provider "aws" {
  region  = var.region
  profile = var.aws_profile != "" ? var.aws_profile : null

  default_tags {
    tags = {
      Project   = var.project
      ManagedBy = "terraform-bootstrap"
    }
  }
}

data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
}

# --- Stan Terraform ------------------------------------------------------------------

resource "aws_s3_bucket" "tfstate" {
  bucket = "${var.project}-tfstate-${local.account_id}"

  lifecycle {
    prevent_destroy = true # utrata stanu = Terraform "zapomina" o calej infrastrukturze
  }
}

resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  versioning_configuration {
    status = "Enabled" # poprzednie wersje stanu do odtworzenia po bledzie
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256" # stan zawiera hasla (np. do bazy)
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket                  = aws_s3_bucket.tfstate.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "tfstate_tls_only" {
  statement {
    sid       = "TylkoHTTPS"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.tfstate.arn, "${aws_s3_bucket.tfstate.arn}/*"]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  policy = data.aws_iam_policy_document.tfstate_tls_only.json
}

# --- GitHub Actions: OIDC zamiast kluczy ------------------------------------------------

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Tylko workflow uruchomione z galezi main tego repozytorium (wdrozenie po akceptacji).
    # Pull requesty i inne galezie nie moga przyjac tej roli.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repo}:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  name                 = "${var.project}-github-deploy"
  description          = "Wdrozenie Deadlock.gg z GitHub Actions (tylko galaz main)."
  assume_role_policy   = data.aws_iam_policy_document.github_trust.json
  max_session_duration = 7200 # budowa obrazu + wymiana serwerow trwa do ok. 45 min
}

# Uprawnienia do zasobow aplikacji (EC2, ELB, RDS, S3, SSM, ACM, Auto Scaling, CloudWatch, Budgets).
# PowerUserAccess nie obejmuje IAM - ponizej waska polityka tylko dla rol "deadlock-*".
resource "aws_iam_role_policy_attachment" "github_power_user" {
  role       = aws_iam_role.github_deploy.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

data "aws_iam_policy_document" "github_iam" {
  statement {
    sid = "RoleSerwerowAplikacji"
    actions = [
      "iam:GetRole", "iam:CreateRole", "iam:DeleteRole", "iam:UpdateRole", "iam:TagRole", "iam:UntagRole",
      "iam:UpdateAssumeRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies",
      "iam:GetRolePolicy", "iam:PutRolePolicy", "iam:DeleteRolePolicy",
      "iam:AttachRolePolicy", "iam:DetachRolePolicy", "iam:ListInstanceProfilesForRole",
      "iam:PassRole",
    ]
    resources = ["arn:aws:iam::${local.account_id}:role/${var.project}-*"]
  }
  statement {
    sid = "ProfileInstancji"
    actions = [
      "iam:GetInstanceProfile", "iam:CreateInstanceProfile", "iam:DeleteInstanceProfile",
      "iam:AddRoleToInstanceProfile", "iam:RemoveRoleFromInstanceProfile",
      "iam:TagInstanceProfile", "iam:UntagInstanceProfile",
    ]
    resources = ["arn:aws:iam::${local.account_id}:instance-profile/${var.project}-*"]
  }
  statement {
    sid       = "BrakZmianRoliWdrozeniowej"
    effect    = "Deny"
    actions   = ["iam:*"]
    resources = [aws_iam_role.github_deploy.arn] # pipeline nie moze poszerzyc wlasnych uprawnien
  }
}

resource "aws_iam_role_policy" "github_iam" {
  name   = "${var.project}-github-iam"
  role   = aws_iam_role.github_deploy.id
  policy = data.aws_iam_policy_document.github_iam.json
}

# --- Wyniki: do wpisania w ustawieniach repozytorium GitHub -----------------------------

output "AWS_ROLE_ARN" {
  description = "Zmienna repozytorium GitHub: Settings > Secrets and variables > Actions > Variables."
  value       = aws_iam_role.github_deploy.arn
}

output "TF_STATE_BUCKET" {
  description = "Zmienna repozytorium GitHub oraz parametr 'bucket' przy terraform init."
  value       = aws_s3_bucket.tfstate.bucket
}
