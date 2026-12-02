output "site_url" {
  description = "Adres strony."
  value       = local.https_active ? "https://${var.domain_name}" : "http://${aws_lb.main.dns_name}"
}

output "alb_dns_name" {
  description = "Adres DNS load balancera (cel rekordu CNAME domeny)."
  value       = aws_lb.main.dns_name
}

output "dns_records_to_create" {
  description = "Rekordy do dodania w panelu DNS domeny (u rejestratora)."
  value = local.has_domain ? concat(
    [for o in aws_acm_certificate.main[0].domain_validation_options : {
      cel     = "walidacja certyfikatu ACM (zostaw na stale - potrzebny do odnawiania)"
      nazwa   = o.resource_record_name
      typ     = o.resource_record_type
      wartosc = o.resource_record_value
    }],
    [{
      cel     = "domena strony -> load balancer"
      nazwa   = var.domain_name
      typ     = "CNAME"
      wartosc = aws_lb.main.dns_name
    }],
    local.has_redirects ? [for o in aws_acm_certificate.redirect[0].domain_validation_options : {
      cel     = "walidacja certyfikatu przekierowania dla ${o.domain_name} (zostaw na stale)"
      nazwa   = o.resource_record_name
      typ     = o.resource_record_type
      wartosc = o.resource_record_value
    }] : [],
    [for d in var.redirect_domains : {
      cel     = "przekierowanie ${d} -> https://${var.domain_name} (nazwa bez subdomeny: rekord ALIAS)"
      nazwa   = d
      typ     = length(split(".", d)) == 2 ? "ALIAS" : "CNAME"
      wartosc = aws_lb.main.dns_name
    }],
  ) : []
}

output "https_enabled" {
  description = "Czy HTTPS jest wlaczony na load balancerze."
  value       = local.https_active
}

output "ami_id" {
  description = "Obraz systemu uzywany przez Launch Template."
  value       = aws_ami_from_instance.app.id
}

output "launch_template" {
  description = "Launch Template i jego aktualna wersja."
  value       = "${aws_launch_template.app.name} (v${aws_launch_template.app.latest_version})"
}

output "autoscaling_group" {
  description = "Nazwa Auto Scaling Group."
  value       = aws_autoscaling_group.app.name
}

output "db_endpoint" {
  description = "Adres bazy RDS (dostepny tylko z serwerow aplikacji)."
  value       = aws_db_instance.main.address
}

output "media_bucket" {
  description = "Bucket S3 na pliki uzytkownikow."
  value       = aws_s3_bucket.media.bucket
}

output "create_admin_command" {
  description = "Utworzenie konta administratora Django (Session Manager na dowolnym serwerze aplikacji)."
  value       = "sudo -u deadlock /opt/deadlock/app/deploy/run.sh manage createsuperuser"
}
