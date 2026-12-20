# S3: pliki uzytkownikow

resource "aws_s3_bucket" "media" {
  bucket = "${local.name}-media-${data.aws_caller_identity.current.account_id}"

  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "media" {
  bucket = aws_s3_bucket.media.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_ownership_controls" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    object_ownership = "BucketOwnerEnforced" # bez ACL - dostep tylko przez IAM
  }
}

data "aws_iam_policy_document" "media_tls_only" {
  statement {
    sid       = "TylkoHTTPS"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.media.arn, "${aws_s3_bucket.media.arn}/*"]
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

resource "aws_s3_bucket_policy" "media" {
  bucket = aws_s3_bucket.media.id
  policy = data.aws_iam_policy_document.media_tls_only.json

  depends_on = [aws_s3_bucket_public_access_block.media]
}

resource "aws_s3_bucket_versioning" "media" {
  bucket = aws_s3_bucket.media.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    id     = "stare-wersje"
    status = "Enabled"
    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  depends_on = [aws_s3_bucket_versioning.media]
}

# Rola IAM serwerow (tylko wlasne parametry i bucket)

data "aws_iam_policy_document" "ec2_assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "app" {
  name               = "${local.name}-ec2-role"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
}

# Session Manager zamiast SSH
resource "aws_iam_role_policy_attachment" "app_ssm_core" {
  role       = aws_iam_role.app.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "app" {
  statement {
    sid       = "ReadAppConfig"
    actions   = ["ssm:GetParametersByPath", "ssm:GetParameters", "ssm:GetParameter"]
    resources = ["arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${trimsuffix(local.ssm_prefix, "/")}*"]
  }

  statement {
    sid       = "MediaBucketObjects"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.media.arn}/*"]
  }

  statement {
    sid       = "MediaBucketList"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.media.arn]
  }
}

resource "aws_iam_role_policy" "app" {
  name   = "${local.name}-app-access"
  role   = aws_iam_role.app.id
  policy = data.aws_iam_policy_document.app.json
}

resource "aws_iam_instance_profile" "app" {
  name = "${local.name}-ec2-profile"
  role = aws_iam_role.app.name
}

# Konfiguracja i sekrety w SSM Parameter Store

resource "random_password" "django_secret_key" {
  length  = 64
  special = false
}

locals {
  # klucze musza byc znane w planie (for_each)
  app_config = merge(
    {
      DJANGO_ALLOWED_HOSTS    = join(",", compact([var.domain_name, aws_lb.main.dns_name]))
      DJANGO_TRUSTED_PROXIES  = "1" # ALB
      DB_HOST                 = aws_db_instance.main.address
      DB_NAME                 = aws_db_instance.main.db_name
      DB_USER                 = aws_db_instance.main.username
      AWS_STORAGE_BUCKET_NAME = aws_s3_bucket.media.bucket
      DJANGO_HSTS_SECONDS     = tostring(var.hsts_seconds)
    },
    local.has_domain ? {
      DJANGO_CSRF_TRUSTED_ORIGINS = join(",", concat(["https://${var.domain_name}"],
      [for d in aws_cloudfront_distribution.main : "https://${d.domain_name}"]))
    } : {},
  )
}

resource "aws_ssm_parameter" "config" {
  for_each = local.app_config

  name  = "${local.ssm_prefix}${each.key}"
  type  = "String"
  value = each.value
}

resource "aws_ssm_parameter" "django_secret_key" {
  name  = "${local.ssm_prefix}DJANGO_SECRET_KEY"
  type  = "SecureString"
  value = random_password.django_secret_key.result
}

resource "aws_ssm_parameter" "db_password" {
  name  = "${local.ssm_prefix}DB_PASSWORD"
  type  = "SecureString"
  value = random_password.db.result
}

locals {
  # zmiana konfiguracji = nowa wersja szablonu i wymiana serwerow
  config_hash = sha256(jsonencode({
    config = local.app_config
    secrets = concat([aws_ssm_parameter.django_secret_key.version, aws_ssm_parameter.db_password.version],
    aws_ssm_parameter.cdn_origin_secret[*].version)
  }))
}
