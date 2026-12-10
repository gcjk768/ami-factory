#!/usr/bin/env bash
# Baseline hardening for every image. The Terratest baseline checks read the
# same settings.
set -euo pipefail

# No SSH login for root, no password login.
install -d -m 0755 /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/50-ami-factory.conf <<'CONF'
PermitRootLogin no
PasswordAuthentication no
CONF
chmod 0600 /etc/ssh/sshd_config.d/50-ami-factory.conf

# No world-writable files in system paths.
find /etc /usr/bin /usr/sbin /usr/local/bin -xdev -type f -perm -0002 -exec chmod o-w {} +

# Record the build for audit.
install -d -m 0755 /etc/ami-factory
date -u +%Y-%m-%dT%H:%M:%SZ > /etc/ami-factory/baked-at
