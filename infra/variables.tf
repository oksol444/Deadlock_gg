variable "project" {
  description = "Nazwa projektu - prefiks nazw zasobow i tag Project."
  type        = string
  default     = "deadlock"
}

variable "region" {
  description = "Region AWS. Dla konta w 'nowym doswiadczeniu AWS' musi to byc region przypisany do projektu."
  type        = string
  default     = "eu-north-1"
}

variable "aws_profile" {
  description = "Profil AWS CLI (aws login --profile <nazwa>)."
  type        = string
  default     = "deadlock"
}

# --- Domena i HTTPS -----------------------------------------------------------

variable "domain_name" {
  description = "Publiczna domena strony, np. aaa.domena.pl. Puste = bez domeny i certyfikatu (tylko HTTP na adresie ALB)."
  type        = string
  default     = ""
}

variable "enable_https" {
  description = <<-EOT
    Etap 2 wdrozenia. false: Terraform zamawia certyfikat ACM i wypisuje rekord DNS do dodania.
    true (po dodaniu rekordu DNS): czeka na wystawienie certyfikatu, dodaje listener HTTPS:443
    i przelacza HTTP:80 na przekierowanie do HTTPS.
  EOT
  type        = bool
  default     = false
}

# --- Aplikacja / obraz systemu -----------------------------------------------

variable "app_branch" {
  description = "Lokalna galaz (zatwierdzone zmiany), z ktorej Terraform pakuje kod do obrazu AMI. Musi zawierac folder deploy/."
  type        = string
  default     = "main"
}

variable "app_version" {
  description = "Etykieta wersji aplikacji. Zmiana (np. v1 -> v2) buduje nowy AMI i wymienia instancje bez przerwy (rolling)."
  type        = string
  default     = "v1"
}

variable "instance_type" {
  description = "Typ instancji EC2 serwerow aplikacji."
  type        = string
  default     = "t3.micro"
}

# --- Skalowanie ---------------------------------------------------------------

variable "asg_min_size" {
  description = "Minimalna liczba instancji (2 = po jednej w kazdej strefie AZ)."
  type        = number
  default     = 2
}

variable "asg_max_size" {
  description = "Maksymalna liczba instancji przy duzym obciazeniu."
  type        = number
  default     = 4
}

variable "asg_cpu_target" {
  description = "Docelowe srednie uzycie CPU (%). Powyzej - ASG dodaje instancje, ponizej - usuwa."
  type        = number
  default     = 50
}

# --- Baza danych ----------------------------------------------------------------

variable "db_instance_class" {
  description = "Klasa instancji RDS."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_engine_version" {
  description = "Wersja PostgreSQL (glowna; wersje poprawkowe RDS aktualizuje sam)."
  type        = string
  default     = "17"
}

variable "db_multi_az" {
  description = "Multi-AZ: zapasowa kopia bazy w drugiej strefie z automatycznym przelaczeniem. Podwaja koszt bazy."
  type        = bool
  default     = false
}

variable "db_skip_final_snapshot" {
  description = "true: 'terraform destroy' usuwa baze bez koncowej kopii (srodowisko studenckie). W produkcji: false."
  type        = bool
  default     = true
}

# --- Koszty ---------------------------------------------------------------------

variable "budget_alert_email" {
  description = "E-mail do alertow budzetu. Puste = budzet nie jest tworzony."
  type        = string
  default     = ""
}

variable "budget_limit_usd" {
  description = "Miesieczny limit budzetu w USD (alerty przy 50%, 80% i 100%)."
  type        = number
  default     = 20
}

variable "detailed_monitoring" {
  description = "Metryki EC2 co 1 min zamiast co 5 min - szybsza reakcja skalowania, ale platne (ok. 2 USD/instancje/mies.)."
  type        = bool
  default     = false
}

# --- Przekierowanie innych nazw domeny na glowny adres --------------------------------

variable "redirect_domains" {
  description = "Dodatkowe nazwy (np. domena bez subdomeny i www), ktore load balancer przekierowuje 301 na https://<domain_name>. Dostaja osobny certyfikat ACM."
  type        = list(string)
  default     = []
}

variable "redirect_https" {
  description = "Etap 2 przekierowania: true po dodaniu rekordow walidacji certyfikatu dla redirect_domains - podpina certyfikat i regule przekierowania na ALB."
  type        = bool
  default     = false
}

# --- E-mail (link aktywacyjny przy rejestracji) ----------------------------------------

variable "email_host" {
  description = "Serwer SMTP, np. email-smtp.eu-north-1.amazonaws.com (Amazon SES) albo smtp.gmail.com. Puste = e-maile trafiaja tylko do logow serwera."
  type        = string
  default     = ""
}

variable "email_port" {
  description = "Port SMTP z STARTTLS."
  type        = number
  default     = 587
}

variable "email_user" {
  description = "Login SMTP (SES: SMTP username, Gmail: adres e-mail)."
  type        = string
  default     = ""
}

variable "email_password" {
  description = "Haslo SMTP (SES: SMTP password, Gmail: haslo aplikacji). Trafia do SSM jako SecureString."
  type        = string
  default     = ""
  sensitive   = true
}

variable "email_from" {
  description = "Nadawca wiadomosci, np. 'Deadlock.gg <no-reply@lashdiff.me>'. Puste = no-reply@<domain_name>."
  type        = string
  default     = ""
}
