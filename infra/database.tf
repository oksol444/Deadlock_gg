# Baza RDS PostgreSQL
# Skalowanie: max_allocated_storage, db_instance_class, db_multi_az, repliki odczytu.

resource "aws_db_subnet_group" "main" {
  name       = "${local.name}-db-subnets"
  subnet_ids = aws_subnet.private[*].id # prywatne podsieci w 2 strefach

  tags = { Name = "${local.name}-db-subnets" }
}

resource "random_password" "db" {
  length           = 32
  special          = true
  override_special = "!#%^*-_=+" # RDS nie przyjmuje znakow / @ " i spacji
}

# CIS PostgreSQL: dziennik polaczen i zmian uprawnien, tylko TLS i SCRAM
resource "aws_db_parameter_group" "main" {
  name_prefix = "${local.name}-pg${var.db_engine_version}-"
  family      = "postgres${var.db_engine_version}"
  description = "Deadlock.gg: ustawienia wg CIS PostgreSQL"

  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "pending-reboot" # wartosc domyslna; inaczej plan stale pokazuje zmiane
  }

  dynamic "parameter" {
    for_each = {
      "rds.accepted_password_auth_method" = "scram"
      "log_connections"                   = "1"
      "log_disconnections"                = "1"
      "log_statement"                     = "ddl"
      "log_lock_waits"                    = "1"
      "pgaudit.log"                       = "ddl,role"
    }
    content {
      name  = parameter.key
      value = parameter.value
    }
  }

  # biblioteki ladowane przy starcie - dziala po restarcie bazy
  parameter {
    name         = "shared_preload_libraries"
    value        = "pg_stat_statements,pg_tle,pgaudit"
    apply_method = "pending-reboot"
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_cloudwatch_log_group" "db" {
  name              = "/aws/rds/instance/${local.name}-db/postgresql"
  retention_in_days = 30
}

resource "aws_db_instance" "main" {
  identifier = "${local.name}-db"

  engine                     = "postgres"
  engine_version             = var.db_engine_version
  auto_minor_version_upgrade = true
  instance_class             = var.db_instance_class

  db_name  = "deadlock"
  username = "deadlock"
  password = random_password.db.result

  storage_type          = "gp3"
  allocated_storage     = 20
  max_allocated_storage = 100 # automatyczne powiekszanie dysku
  storage_encrypted     = true

  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  multi_az               = var.db_multi_az

  backup_retention_period = 1
  copy_tags_to_snapshot   = true

  parameter_group_name            = aws_db_parameter_group.main.name
  enabled_cloudwatch_logs_exports = ["postgresql"]

  # przed terraform destroy: apply z -var db_deletion_protection=false
  deletion_protection       = var.db_deletion_protection
  skip_final_snapshot       = var.db_skip_final_snapshot
  final_snapshot_identifier = var.db_skip_final_snapshot ? null : "${local.name}-db-final"
  apply_immediately         = true

  tags = { Name = "${local.name}-db" }

  depends_on = [aws_cloudwatch_log_group.db]
}
