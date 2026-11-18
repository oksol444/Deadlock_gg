# --- S3: pliki wgrywane przez uzytkownikow (awatary, ikony) --------------------------
# Plik wgrany przez jeden serwer musi byc widoczny z pozostalych - dlatego nie lezy na dysku EC2.

resource "aws_s3_bucket" "media" {
  bucket = "${local.name}-media-${data.aws_caller_identity.current.account_id}" # nazwy bucketow sa globalne

  # Pozwala 'terraform destroy' usunac bucket razem z plikami. W produkcji: false.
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

# --- Rola IAM serwerow aplikacji ---------------------------------------------------------
# Serwery dostaja uprawnienia przez role (tymczasowe dane logowania z metadanych instancji).
# Na dyskach nie ma zadnych kluczy AWS. Zasada najmniejszych uprawnien: tylko wlasne
# parametry i wlasny bucket.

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

# Session Manager: dostep do konsoli serwera bez SSH, kluczy i otwartego portu 22.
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

# --- Konfiguracja i sekrety: SSM Parameter Store ----------------------------------------
# Serwery pobieraja je przy starcie (deploy/load_ssm_env.py). Obraz AMI nie zawiera sekretow.

resource "random_password" "django_secret_key" {
  length  = 64
  special = false
}

locals {
  # Parametry jawne. Klucze musza byc znane juz na etapie planu (for_each), dlatego parametr
  # zalezny od domeny jest dodawany warunkowo, a nie filtrowany po wartosci.
  app_config = merge(
    {
      DJANGO_ALLOWED_HOSTS    = join(",", compact([var.domain_name, aws_lb.main.dns_name]))
      DJANGO_TRUSTED_PROXIES  = "1" # przed aplikacja stoi jeden zaufany proxy: ALB
      DB_HOST                 = aws_db_instance.main.address
      DB_NAME                 = aws_db_instance.main.db_name
      DB_USER                 = aws_db_instance.main.username
      AWS_STORAGE_BUCKET_NAME = aws_s3_bucket.media.bucket
    },
    local.has_domain ? { DJANGO_CSRF_TRUSTED_ORIGINS = "https://${var.domain_name}" } : {},
    local.has_email ? {
      EMAIL_HOST                = var.email_host
      EMAIL_PORT                = tostring(var.email_port)
      DJANGO_DEFAULT_FROM_EMAIL = var.email_from != "" ? var.email_from : "Deadlock.gg <no-reply@${var.domain_name}>"
    } : {},
    local.has_email && var.email_user != "" ? { EMAIL_HOST_USER = var.email_user } : {},
  )
}

locals {
  has_email = var.email_host != ""
}

# Haslo SMTP - jak pozostale sekrety: szyfrowane KMS, odczytywane przez role IAM serwera.
resource "aws_ssm_parameter" "email_password" {
  count = local.has_email ? 1 : 0

  name  = "${local.ssm_prefix}EMAIL_HOST_PASSWORD"
  type  = "SecureString"
  value = var.email_password

  lifecycle {
    precondition {
      condition     = var.email_password != ""
      error_message = "Ustaw email_password (haslo SMTP), gdy podajesz email_host."
    }
  }
}

resource "aws_ssm_parameter" "config" {
  for_each = local.app_config

  name  = "${local.ssm_prefix}${each.key}"
  type  = "String"
  value = each.value
}

resource "aws_ssm_parameter" "django_secret_key" {
  name  = "${local.ssm_prefix}DJANGO_SECRET_KEY"
  type  = "SecureString" # szyfrowane kluczem KMS
  value = random_password.django_secret_key.result
}

resource "aws_ssm_parameter" "db_password" {
  name  = "${local.ssm_prefix}DB_PASSWORD"
  type  = "SecureString"
  value = random_password.db.result
}

locals {
  # Zmiana konfiguracji => nowa wersja Launch Template => ASG wymienia instancje (rolling),
  # zeby wszystkie serwery wczytaly nowe ustawienia.
  config_hash = sha256(jsonencode({
    config = local.app_config
    secrets = concat([aws_ssm_parameter.django_secret_key.version, aws_ssm_parameter.db_password.version],
    aws_ssm_parameter.email_password[*].version)
  }))
}
