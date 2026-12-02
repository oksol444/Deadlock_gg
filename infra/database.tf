# --- Baza danych: RDS PostgreSQL ---------------------------------------------------
# Jedna wspolna baza dla wszystkich serwerow aplikacji (dane, sesje logowania, limit prob
# logowania, blokady migracji). Dzieki temu serwery sa bezstanowe i mozna je dowolnie
# dodawac i usuwac.
#
# Gotowosc do skalowania:
#   * dysk rosnie sam (max_allocated_storage),
#   * wiekszy serwer = zmiana db_instance_class (skalowanie pionowe),
#   * db_multi_az = true daje zapasowa kopie w drugiej strefie z automatycznym przelaczeniem,
#   * repliki do odczytu mozna dodac zasobem aws_db_instance z replicate_source_db.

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

  # Srodowisko studenckie: 'terraform destroy' ma usuwac wszystko bez pytan.
  # W produkcji: deletion_protection = true i skip_final_snapshot = false.
  deletion_protection       = false
  skip_final_snapshot       = var.db_skip_final_snapshot
  final_snapshot_identifier = var.db_skip_final_snapshot ? null : "${local.name}-db-final"
  apply_immediately         = true

  tags = { Name = "${local.name}-db" }
}
