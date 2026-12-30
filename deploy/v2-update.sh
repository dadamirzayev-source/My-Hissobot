#!/usr/bin/env bash
# Обновление MY HISSOBOT 2.0. Запуск от root:  bash /opt/my-hissobot/deploy/v2-update.sh
set -uo pipefail
cd /opt/my-hissobot
git pull -q

# Адрес с https для мини-приложения в Telegram (один раз). Своего домена нет —
# берём бесплатный вида hissob.1-2-3-4.sslip.io, он всегда указывает на IP этого сервера.
if ! grep -q '^WEB_DOMAIN=.\+' .env; then
  IP=$(echo "${SSH_CONNECTION:-}" | awk '{print $3}')
  [ -n "$IP" ] || IP=$(hostname -I | awk '{print $1}')
  busy=$(ss -ltnH '( sport = :80 or sport = :443 )' 2>/dev/null)
  if [ -n "$IP" ] && [ -z "$busy" ]; then
    sed -i '/^WEB_DOMAIN=/d;/^COMPOSE_PROFILES=/d' .env
    echo "WEB_DOMAIN=hissob.$(echo "$IP" | tr . -).sslip.io" >> .env
    echo "COMPOSE_PROFILES=https" >> .env
    command -v ufw >/dev/null && { ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null; } || true
  else
    echo "Порты 80/443 заняты другим сайтом. Для мини-приложения запустите:  bash /opt/my-hissobot/deploy/https.sh"
  fi
fi

docker compose up -d --build --quiet-pull 2>&1 | tail -2
sleep 8
curl -s http://127.0.0.1:8010/api/health && echo " — сервер работает"
D=$(grep '^WEB_DOMAIN=' .env | cut -d= -f2)
if [ -n "$D" ]; then
  sleep 10
  if curl -s --max-time 20 "https://$D/api/health" >/dev/null; then
    echo "Мини-приложение: https://$D/tma/ — работает"
  else
    echo "https ещё настраивается (сертификат). Через минуту запустите эту же команду ещё раз."
  fi
fi
