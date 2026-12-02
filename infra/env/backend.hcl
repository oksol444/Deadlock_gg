# Wspolny stan Terraform w S3. Nazwe bucketu (zawiera numer konta) podaje sie osobno:
#   terraform init -backend-config=env/backend.hcl -backend-config="bucket=<state_bucket z infra/bootstrap>"
# Lokalnie dodatkowo: -backend-config="profile=deadlock"
key          = "deadlock/prod.tfstate"
region       = "eu-north-1"
encrypt      = true
use_lockfile = true # blokada stanu - dwa wdrozenia naraz nie zepsuja infrastruktury
