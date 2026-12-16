#!/usr/bin/env bash
# Utwardzenie Ubuntu 24.04 wg CIS Benchmark v1.0.0 i DISA STIG V1R6 (wybrane zalecenia).
# Uruchamiane jako root na koncu budowy obrazu AMI (setup_instance.sh). Opis i odstepstwa: docs/BENCHMARKI.md
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
HERE=$(cd "$(dirname "$0")" && pwd)
VPC_CIDR=${VPC_CIDR:-10.20.0.0/16}

echo "==> Zbedne pakiety (SSH niepotrzebny: dostep przez Session Manager)"
apt-get purge -y ec2-instance-connect openssh-server openssh-sftp-server \
  telnet inetutils-telnet ftp tnftp rsync apport || true
apt-get install -y ufw auditd audispd-plugins apparmor-utils libpam-pwquality
apt-get autoremove -y --purge

echo "==> Konta: bez uzytkownika 'ubuntu', bez pustych hasel"
cat >/etc/cloud/cloud.cfg.d/99-deadlock.cfg <<'EOF'
users: []
disable_root: true
ssh_pwauth: false
EOF
userdel -r ubuntu 2>/dev/null || true
rm -f /etc/sudoers.d/90-cloud-init-users
sed -i -E 's/\s+nullok\b//' /etc/pam.d/common-auth /etc/pam.d/common-password /usr/share/pam-configs/unix

set_key() { # plik klucz wartosc separator
  if grep -qE "^$2\b" "$1"; then sed -i -E "s|^$2\b.*|$2$4$3|" "$1"; else echo "$2$4$3" >>"$1"; fi
}
# hasel systemowych nie uzywamy; regula na wypadek ustawienia hasla recznie
cat >/etc/security/pwquality.conf <<'EOF'
minlen = 15
dcredit = -1
ucredit = -1
lcredit = -1
ocredit = -1
minclass = 4
difok = 8
maxrepeat = 3
maxsequence = 3
dictcheck = 1
enforcing = 1
enforce_for_root
EOF
set_key /etc/login.defs PASS_MAX_DAYS 60 " "
set_key /etc/login.defs PASS_MIN_DAYS 1 " "
set_key /etc/login.defs UMASK 077 " "
set_key /etc/default/useradd INACTIVE 35 "="
for f in /etc/bash.bashrc /etc/profile; do grep -q '^umask 077' "$f" || echo 'umask 077' >>"$f"; done
printf 'TMOUT=600\nreadonly TMOUT\nexport TMOUT\n' >/etc/profile.d/tmout.sh
printf '* hard core 0\n* hard maxlogins 10\n' >/etc/security/limits.d/10-deadlock.conf

# su tylko dla (pustej) grupy sugroup
getent group sugroup >/dev/null || groupadd sugroup
grep -q 'pam_wheel.so use_uid group=sugroup' /etc/pam.d/su ||
  sed -i '/pam_rootok.so/a auth required pam_wheel.so use_uid group=sugroup' /etc/pam.d/su

cat >/etc/sudoers.d/10-deadlock <<'EOF'
Defaults use_pty
Defaults logfile=/var/log/sudo.log
Defaults timestamp_timeout=0
EOF
chmod 0440 /etc/sudoers.d/10-deadlock
visudo -qcf /etc/sudoers

echo "==> Jadro: parametry sieci i pamieci"
cat >/etc/sysctl.d/99-deadlock.conf <<'EOF'
fs.suid_dumpable = 0
kernel.dmesg_restrict = 1
kernel.kptr_restrict = 2
kernel.randomize_va_space = 2
kernel.yama.ptrace_scope = 1
net.ipv4.ip_forward = 0
net.ipv4.tcp_syncookies = 1
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv4.conf.all.secure_redirects = 0
net.ipv4.conf.default.secure_redirects = 0
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0
net.ipv4.conf.all.accept_source_route = 0
net.ipv4.conf.default.accept_source_route = 0
net.ipv4.conf.all.rp_filter = 1
net.ipv4.conf.default.rp_filter = 1
net.ipv4.conf.all.log_martians = 1
net.ipv4.conf.default.log_martians = 1
net.ipv4.icmp_echo_ignore_broadcasts = 1
net.ipv4.icmp_ignore_bogus_error_responses = 1
net.ipv6.conf.all.forwarding = 0
net.ipv6.conf.all.accept_ra = 0
net.ipv6.conf.default.accept_ra = 0
net.ipv6.conf.all.accept_redirects = 0
net.ipv6.conf.default.accept_redirects = 0
net.ipv6.conf.all.accept_source_route = 0
net.ipv6.conf.default.accept_source_route = 0
EOF

# Ubuntu ustawia tu slabszy tryb (2)
sed -i -E 's/^(net\.ipv4\.conf\.(all|default)\.rp_filter)=2/\1=1/' /etc/sysctl.d/10-network-security.conf

echo "==> Jadro: AppArmor i audyt od startu systemu"
grep -q 'audit=1' /etc/default/grub ||
  sed -i -E 's/^(GRUB_CMDLINE_LINUX=")(.*)"/\1\2 apparmor=1 security=apparmor audit=1 audit_backlog_limit=8192"/' /etc/default/grub
update-grub

echo "==> Jadro: nieuzywane moduly"
: >/etc/modprobe.d/deadlock.conf
for m in cramfs freevxfs hfs hfsplus jffs2 udf usb-storage dccp sctp rds tipc; do
  printf 'install %s /bin/false\nblacklist %s\n' "$m" "$m" >>/etc/modprobe.d/deadlock.conf
done

echo "==> /tmp i /dev/shm bez uruchamiania programow"
grep -qE '\s/dev/shm\s' /etc/fstab ||
  echo 'tmpfs /dev/shm tmpfs defaults,rw,nosuid,nodev,noexec,relatime 0 0' >>/etc/fstab
grep -qE '\s/tmp\s' /etc/fstab ||
  echo 'tmpfs /tmp tmpfs defaults,rw,nosuid,nodev,noexec,relatime,size=256M,mode=1777 0 0' >>/etc/fstab

echo "==> Zapora lokalna (druga warstwa po Security Group)"
sed -i -E 's|^(net/ipv4/conf/(all\|default)/log_martians)=0|\1=1|' /etc/ufw/sysctl.conf
ufw --force reset >/dev/null
ufw default deny incoming
ufw default deny outgoing
ufw default deny routed
ufw allow in on lo
ufw allow out on lo
ufw deny in from 127.0.0.0/8
ufw deny in from ::1
ufw allow in proto tcp from "$VPC_CIDR" to any port 8000 comment 'Gunicorn z ALB'
ufw allow out proto tcp to any port 443 comment 'SSM, S3, API, aktualizacje'
ufw allow out proto tcp to any port 80 comment 'metadane EC2, repozytoria apt'
ufw allow out proto tcp to "$VPC_CIDR" port 5432 comment 'RDS PostgreSQL'
ufw allow out 53 comment 'DNS'
ufw allow out proto udp to any port 123 comment 'NTP'
ufw allow out proto udp to any port 67 comment 'DHCP'
ufw --force enable

echo "==> Dziennik audytu i dzienniki systemowe"
install -m 0600 -o root -g root "$HERE"/audit/*.rules /etc/audit/rules.d/
sed -i -E 's/^log_group = .*/log_group = root/; s/^space_left = .*/space_left = 25%/' /etc/audit/auditd.conf
chown -R root:root /var/log/audit
systemctl enable auditd
mkdir -p /etc/systemd/journald.conf.d
cat >/etc/systemd/journald.conf.d/deadlock.conf <<'EOF'
[Journal]
Storage=persistent
Compress=yes
SystemMaxUse=500M
EOF
chmod u-s,g-xws,o-xwrt /usr/bin/journalctl
find /var/log -type f -perm /u+xs,g+xws,o+xwrt ! -name '[bw]tmp*' ! -name 'lastlog*' \
  -exec chmod u-xs,g-xws,o-xwrt {} +

echo "==> Uprawnienia, cron, komunikaty"
chmod 0600 /etc/crontab
chmod 0700 /etc/cron.hourly /etc/cron.daily /etc/cron.weekly /etc/cron.monthly /etc/cron.d
for f in /etc/cron.allow /etc/at.allow; do touch "$f"; chown root:root "$f"; chmod 0640 "$f"; done
chgrp crontab /etc/cron.allow
echo 'Authorized users only. All activity may be monitored and reported.' | tee /etc/issue >/etc/issue.net
systemctl mask ctrl-alt-del.target

echo "==> Automatyczne poprawki bezpieczenstwa"
cat >/etc/apt/apt.conf.d/52deadlock <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
EOF

echo "==> Utwardzanie zakonczone"
