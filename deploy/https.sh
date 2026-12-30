#!/usr/bin/env bash
# https для мини-приложения, когда порты 80/443 уже заняты nginx на этом сервере (другой сайт).
# Ничего у других сайтов не меняет: добавляет в nginx ещё один отдельный адрес и сертификат для него.
# Запуск от root:  bash /opt/my-hissobot/deploy/https.sh
set -uo pipefail
cd /opt/my-hissobot

IP=$(echo "${SSH_CONNECTION:-}" | awk '{print $3}')
[ -n "$IP" ] || IP=$(hostname -I | awk '{print $1}')
D="$(echo "$IP" | tr . -).sslip.io"

if ! ss -ltnp '( sport = :80 or sport = :443 )' | grep -q nginx; then
  echo "Порты 80/443 держит не nginx. Пришлите этот вывод:"; ss -ltnp '( sport = :80 or sport = :443 )'
  docker ps --format '{{.Names}}  {{.Image}}  {{.Ports}}' 2>/dev/null; exit 1
fi

CONF=/etc/nginx/sites-available/hissobot-tma
cat > "$CONF" <<NGX
# MY HISSOBOT: мини-приложение в Telegram (отдельный адрес, другие сайты не трогает)
server {
    listen 80;
    server_name $D;
    client_max_body_size 20m;
    location / {
        proxy_pass http://127.0.0.1:8010;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
NGX
ln -sf "$CONF" /etc/nginx/sites-enabled/hissobot-tma
if ! nginx -t 2>/dev/null; then
  rm -f /etc/nginx/sites-enabled/hissobot-tma; echo "nginx не принял настройку, всё вернул как было."; nginx -t; exit 1
fi
systemctl reload nginx

command -v certbot >/dev/null || { apt-get update -qq; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq certbot python3-certbot-nginx >/dev/null; }
if ! certbot --nginx -d "$D" --non-interactive --agree-tos --register-unsafely-without-email --redirect >/tmp/certbot.log 2>&1; then
  echo "Сертификат не получен. Последние строки:"; tail -8 /tmp/certbot.log; exit 1
fi

sed -i '/^WEB_DOMAIN=/d;/^COMPOSE_PROFILES=/d' .env
echo "WEB_DOMAIN=$D" >> .env
docker compose up -d 2>&1 | tail -1
sleep 8
if curl -s --max-time 20 "https://$D/api/health" >/dev/null; then
  echo "Мини-приложение: https://$D/tma/ — работает. Закройте и откройте Telegram, в боте появится кнопка «📱 Nano»."
else
  echo "https не отвечает. Пришлите этот вывод."
fi
