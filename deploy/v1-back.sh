#!/usr/bin/env bash
# Вернуться на старую версию: остановить 2.0 и запустить прежнюю службу.
set -uo pipefail
cd /opt/my-hissobot
docker compose stop
systemctl enable --now hissobot
echo "Старая версия запущена"
