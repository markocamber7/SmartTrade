#!/usr/bin/env bash
# Jednokratna priprema Ubuntu servera (Oracle Cloud Always Free, Hetzner, stari PC s Ubuntuom…) za SmartTrade 24/7.
# Pokreni na serveru:  bash scripts/server_setup.sh
set -euo pipefail
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
  echo "Docker instaliran. Odjavi se i ponovno prijavi (ili 'newgrp docker'), pa pokreni skriptu opet."
  exit 0
fi
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  echo "Nema .env. Kopiraj svoj .env s laptopa (scp .env korisnik@server:~/SmartTrade/.env) i pokreni opet."
  exit 1
fi
grep -q '^DOMAIN=.\+' .env || { echo "Dodaj u .env: DOMAIN=tvoja-poddomena.duckdns.org"; exit 1; }
if grep -qE '^API_TOKEN=(change-me|change-me-local-token)?$' .env; then
  echo "API_TOKEN je zadani — postavi dugačak nasumični token (npr. 'openssl rand -hex 24') prije izlaganja internetu."
  exit 1
fi
# server s malo RAM-a (npr. 4 GB): 4 GB swapa da izgradnja i baza ne padnu bez memorije
if [ -z "$(swapon --show 2>/dev/null)" ] && [ "$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)" -lt 7000 ]; then
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
# firewall: samo SSH, HTTP i HTTPS
if command -v ufw >/dev/null; then sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw --force enable; fi
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
echo "Gotovo. Otvori https://$(grep '^DOMAIN=' .env | cut -d= -f2) na mobitelu i dodaj na početni zaslon."
