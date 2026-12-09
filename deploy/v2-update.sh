#!/usr/bin/env bash
# Обновление MY HISSOBOT 2.0. Запуск от root:  bash /opt/my-hissobot/deploy/v2-update.sh
set -uo pipefail
cd /opt/my-hissobot
git pull -q
docker compose up -d --build --quiet-pull 2>&1 | tail -2
sleep 8
curl -s http://127.0.0.1:8010/api/health && echo " — сервер работает"
