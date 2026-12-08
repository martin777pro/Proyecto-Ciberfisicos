#!/usr/bin/env bash
# Revierte endurecer.sh:  sudo bash edge/tools/seguridad/deshacer.sh
set -uo pipefail
rm -f /etc/ssh/sshd_config.d/10-cps.conf && systemctl reload ssh
command -v ufw >/dev/null && ufw --force disable
command -v nft >/dev/null && nft delete table inet cps 2>/dev/null
systemctl disable cps-firewall 2>/dev/null
echo "SSH con contraseña y firewall desactivados de nuevo. Los permisos de data/ se mantienen."
