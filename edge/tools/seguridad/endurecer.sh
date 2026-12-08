#!/usr/bin/env bash
# SSH solo con llave, firewall, permisos de la base y token del dashboard
#   sudo bash edge/tools/seguridad/endurecer.sh 192.168.137.0/24
# Se revierte con deshacer.sh
set -euo pipefail

SUBRED="${1:-192.168.137.0/24}"
USUARIO="${SUDO_USER:-h3}"
HOME_U="$(getent passwd "$USUARIO" | cut -d: -f6)"
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Correr con sudo"; exit 1
fi

# sin una llave autorizada, desactivar la contraseña dejaría la Pi sin acceso
if [[ ! -s "$HOME_U/.ssh/authorized_keys" ]]; then
  echo "No hay llaves en $HOME_U/.ssh/authorized_keys. Primero, desde el PC: ssh-copy-id $USUARIO@<ip-de-la-pi>"
  exit 1
fi

echo "== 1) SSH solo con llave"
cat > /etc/ssh/sshd_config.d/10-cps.conf <<EOF
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
sshd -t
systemctl reload ssh

echo "== 2) Firewall (subred $SUBRED)"
if command -v ufw >/dev/null; then
  ufw --force reset
  ufw default deny incoming
  ufw default allow outgoing
  for p in 22 8080; do
    ufw allow from "$SUBRED" to any port "$p" proto tcp
    ufw allow from fe80::/10 to any port "$p" proto tcp
  done
  ufw --force enable
  ufw status verbose
elif command -v nft >/dev/null; then
  cat > /etc/nftables-cps.conf <<EOF
table inet cps {
  chain input {
    type filter hook input priority 0; policy drop;
    iif lo accept
    ct state established,related accept
    ip protocol icmp accept
    ip6 nexthdr icmpv6 accept
    udp dport { 67, 68, 546, 547 } accept
    ip saddr $SUBRED tcp dport { 22, 8080 } accept
    ip6 saddr fe80::/10 tcp dport { 22, 8080 } accept
  }
}
EOF
  nft delete table inet cps 2>/dev/null || true
  nft -f /etc/nftables-cps.conf
  nft list table inet cps
  # para que las reglas vuelvan solas al encender la Pi
  cat > /etc/systemd/system/cps-firewall.service <<EOF
[Unit]
Description=H3 reglas del firewall
Before=network-pre.target
Wants=network-pre.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=$(command -v nft) -f /etc/nftables-cps.conf

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable cps-firewall
else
  echo "No hay ufw ni nft: instalar con 'sudo apt install ufw' y volver a correr"
fi

echo "== 3) Permisos de la base de datos"
mkdir -p "$REPO/data"
chown "$USUARIO:$USUARIO" "$REPO/data"
chmod 700 "$REPO/data"
for f in "$REPO"/data/*.db "$REPO"/data/*.db-wal "$REPO"/data/*.db-shm; do
  [[ -e "$f" ]] && chown "$USUARIO:$USUARIO" "$f" && chmod 600 "$f"
done
ls -la "$REPO/data"

echo "== 4) Token del dashboard"
mkdir -p "$HOME_U/.config/cps"
if [[ ! -s "$HOME_U/.config/cps/token" ]]; then
  printf 'CPS_TOKEN=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(16))')" > "$HOME_U/.config/cps/token"
fi
chown -R "$USUARIO:$USUARIO" "$HOME_U/.config/cps"
chmod 700 "$HOME_U/.config/cps"
chmod 600 "$HOME_U/.config/cps/token"
echo "Token en $HOME_U/.config/cps/token (lo lee el servicio cps-dashboard)"
echo "Listo."
