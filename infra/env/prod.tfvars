# Produkcja (bez sekretow). app_version i app_branch ustawia pipeline.

domain_name  = "aaa.lashdiff.me"
enable_https = true

db_deletion_protection = true

budget_alert_email = ""
budget_limit_usd   = 20

redirect_domains = ["lashdiff.me", "www.lashdiff.me"]
redirect_https   = true

# Zabezpieczenia srodowiska. WAF i IDS kosztuja - wlaczane tylko na prezentacje:
# terraform apply -var-file=env/prod.tfvars -var-file=env/prezentacja.tfvars
hsts_seconds = 86400
enable_cdn   = true
enable_waf   = false
enable_ids   = false
