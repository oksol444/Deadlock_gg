variable "project" {
  description = "Prefiks nazw zasobow."
  type        = string
  default     = "deadlock"
}

variable "region" {
  description = "Region AWS."
  type        = string
  default     = "eu-north-1"
}

variable "aws_profile" {
  description = "Profil AWS CLI. Puste = poswiadczenia ze srodowiska (CI)."
  type        = string
  default     = "deadlock"
}

# Domena i HTTPS

variable "domain_name" {
  description = "Domena strony. Puste = tylko HTTP na adresie ALB."
  type        = string
  default     = ""
}

variable "enable_https" {
  description = "true po dodaniu rekordu walidacji DNS: listener HTTPS i przekierowanie z HTTP."
  type        = bool
  default     = false
}

# Aplikacja / obraz systemu

variable "app_branch" {
  description = "Galaz z kodem do obrazu AMI."
  type        = string
  default     = "main"
}

variable "app_version" {
  description = "Wersja aplikacji; zmiana buduje nowy obraz."
  type        = string
  default     = "v1"
}

variable "instance_type" {
  description = "Typ instancji EC2."
  type        = string
  default     = "t3.micro"
}

# Skalowanie

variable "asg_min_size" {
  description = "Minimalna liczba instancji."
  type        = number
  default     = 2
}

variable "asg_max_size" {
  description = "Maksymalna liczba instancji."
  type        = number
  default     = 4
}

variable "asg_cpu_target" {
  description = "Docelowe srednie CPU (%)."
  type        = number
  default     = 50
}

# Baza danych

variable "db_instance_class" {
  description = "Klasa instancji RDS."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_engine_version" {
  description = "Wersja glowna PostgreSQL."
  type        = string
  default     = "17"
}

variable "db_multi_az" {
  description = "Kopia bazy w drugiej strefie (podwaja koszt)."
  type        = bool
  default     = false
}

variable "db_skip_final_snapshot" {
  description = "Usuwanie bazy bez koncowej kopii."
  type        = bool
  default     = true
}

variable "db_deletion_protection" {
  description = "Blokada usuniecia bazy. Przed terraform destroy ustaw false i wykonaj apply."
  type        = bool
  default     = false
}

variable "logs_retention_days" {
  description = "Ile dni trzymac dzienniki audytu w S3."
  type        = number
  default     = 90
}

# Koszty

variable "budget_alert_email" {
  description = "E-mail do alertow budzetu (puste = bez budzetu)."
  type        = string
  default     = ""
}

variable "budget_limit_usd" {
  description = "Miesieczny limit budzetu w USD."
  type        = number
  default     = 20
}

variable "detailed_monitoring" {
  description = "Metryki EC2 co 1 min (platne)."
  type        = bool
  default     = false
}

# Przekierowanie innych nazw domeny na glowny adres

variable "redirect_domains" {
  description = "Nazwy przekierowywane 301 na domain_name."
  type        = list(string)
  default     = []
}

variable "redirect_https" {
  description = "true po dodaniu rekordow walidacji dla redirect_domains."
  type        = bool
  default     = false
}

# Zabezpieczenia srodowiska

variable "hsts_seconds" {
  description = "Czas waznosci naglowka Strict-Transport-Security (0 = bez HSTS)."
  type        = number
  default     = 0
}

variable "enable_cdn" {
  description = "CloudFront przed strona (wymaga HTTPS). W darmowym limicie."
  type        = bool
  default     = true
}

variable "enable_waf" {
  description = "AWS WAF na load balancerze (ok. 0,40 USD dziennie)."
  type        = bool
  default     = false
}

variable "enable_ids" {
  description = "IDS: VPC Flow Logs + wykrywanie skanerow (Lambda); z enable_waf takze blokada IP (IPS)."
  type        = bool
  default     = false
}

variable "ids_min_rejects" {
  description = "Liczba odrzuconych polaczen z jednego IP w oknie, od ktorej IP jest uznawany za skaner."
  type        = number
  default     = 3
}
