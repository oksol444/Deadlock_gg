# --- Siec ----------------------------------------------------------------------
# Wlasne VPC: podsieci publiczne (ALB + serwery aplikacji) i prywatne (baza danych).
# Bez NAT Gateway (~32 USD/mies.): serwery maja publiczny IP tylko po to, zeby same mogly
# wyjsc do internetu (API Deadlocka, SSM, aktualizacje). Z internetu nie da sie do nich
# polaczyc - Security Group wpuszcza ruch wylacznie z load balancera.
# W produkcji: serwery w podsieciach prywatnych + NAT Gateway lub VPC endpoints.

resource "aws_vpc" "main" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "${local.name}-vpc" }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = { Name = "${local.name}-igw" }
}

resource "aws_subnet" "public" {
  count = length(local.azs)

  vpc_id                  = aws_vpc.main.id
  availability_zone       = local.azs[count.index]
  cidr_block              = cidrsubnet(aws_vpc.main.cidr_block, 8, count.index) # 10.20.0.0/24, 10.20.1.0/24
  map_public_ip_on_launch = true

  tags = { Name = "${local.name}-public-${local.azs[count.index]}" }
}

resource "aws_subnet" "private" {
  count = length(local.azs)

  vpc_id            = aws_vpc.main.id
  availability_zone = local.azs[count.index]
  cidr_block        = cidrsubnet(aws_vpc.main.cidr_block, 8, count.index + 10) # 10.20.10.0/24, 10.20.11.0/24

  tags = { Name = "${local.name}-private-${local.azs[count.index]}" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = { Name = "${local.name}-public-rt" }
}

resource "aws_route_table_association" "public" {
  count = length(aws_subnet.public)

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

# Podsieci prywatne zostaja przy domyslnej tablicy tras VPC (tylko ruch lokalny) -
# baza danych nie ma zadnej drogi do internetu ani z internetu.

# --- Security Groups: lancuch ALB -> aplikacja -> baza ------------------------------

resource "aws_security_group" "alb" {
  name        = "${local.name}-alb-sg"
  description = "Load balancer: HTTP/HTTPS z internetu"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${local.name}-alb-sg" }
}

resource "aws_vpc_security_group_ingress_rule" "alb_http" {
  security_group_id = aws_security_group.alb.id
  description       = "HTTP z internetu (przekierowanie na HTTPS)"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}

resource "aws_vpc_security_group_ingress_rule" "alb_https" {
  security_group_id = aws_security_group.alb.id
  description       = "HTTPS z internetu"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}

resource "aws_vpc_security_group_egress_rule" "alb_to_app" {
  security_group_id            = aws_security_group.alb.id
  description                  = "Ruch i health checki tylko do serwerow aplikacji"
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = 8000
  to_port                      = 8000
}

resource "aws_security_group" "app" {
  name        = "${local.name}-app-sg"
  description = "Serwery aplikacji: port 8000 tylko z load balancera"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${local.name}-app-sg" }
}

resource "aws_vpc_security_group_ingress_rule" "app_from_alb" {
  security_group_id            = aws_security_group.app.id
  description                  = "Gunicorn - wylacznie z ALB (brak SSH: dostep przez Session Manager)"
  referenced_security_group_id = aws_security_group.alb.id
  ip_protocol                  = "tcp"
  from_port                    = 8000
  to_port                      = 8000
}

resource "aws_vpc_security_group_egress_rule" "app_out" {
  security_group_id = aws_security_group.app.id
  description       = "Wyjscie: baza danych, SSM, S3, API Deadlocka"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}

resource "aws_security_group" "db" {
  name        = "${local.name}-db-sg"
  description = "Baza danych: PostgreSQL tylko z serwerow aplikacji"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${local.name}-db-sg" }
}

resource "aws_vpc_security_group_ingress_rule" "db_from_app" {
  security_group_id            = aws_security_group.db.id
  description                  = "PostgreSQL - wylacznie z serwerow aplikacji"
  referenced_security_group_id = aws_security_group.app.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

# Instancja budujaca obraz AMI: zadnego ruchu przychodzacego.
resource "aws_security_group" "builder" {
  name        = "${local.name}-builder-sg"
  description = "Budowanie AMI: tylko ruch wychodzacy"
  vpc_id      = aws_vpc.main.id

  tags = { Name = "${local.name}-builder-sg" }
}

resource "aws_vpc_security_group_egress_rule" "builder_out" {
  security_group_id = aws_security_group.builder.id
  description       = "Pobranie pakietow i kodu aplikacji"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}
