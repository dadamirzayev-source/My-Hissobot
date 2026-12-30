#!/usr/bin/env bash
# https для мини-приложения, когда порты 80/443 уже заняты другим сайтом (Caddy или nginx).
# Ничего у других сайтов не меняет: добавляет ещё один отдельный адрес и сертификат для него.
# Перед изменением делает копию настроек, при ошибке возвращает всё как было.
# Запуск от root:  bash /opt/my-hissobot/deploy/https.sh
set -uo pipefail
cd /opt/my-hissobot

IP=$(echo "${SSH_CONNECTION:-}" | awk '{print $3}')
[ -n "$IP" ] || IP=$(hostname -I | awk '{print $1}')
D="$(echo "$IP" | tr . -).sslip.io"


# ---------- порты держит Caddy (на сервере или в Docker) ----------
CPID=$(ss -ltnpH '( sport = :443 )' | grep -o '"caddy",pid=[0-9]*' | head -1 | grep -o '[0-9]*$')
if [ -n "$CPID" ]; then
  CFG=$(tr '\0' '\n' < /proc/$CPID/cmdline | grep -A1 -x -- '--config' | tail -1)
  [ -n "$CFG" ] && [ "$CFG" != "--config" ] || CFG=/etc/caddy/Caddyfile
  CT=""
  if ! systemctl is-active -q caddy 2>/dev/null; then
    for c in $(docker ps -q 2>/dev/null); do
      [ "$(docker inspect -f '{{.State.Pid}}' "$c")" = "$CPID" ] && CT=$c
    done
  fi
  # Caddy в Docker — его файл виден через /proc; Caddy на сервере — обычный путь
  # (служба caddy видит /etc только для чтения, а нам с сервера писать можно)
  if [ -n "$CT" ]; then FILE=/proc/$CPID/root$CFG; else FILE=$CFG; fi
  if [ ! -f "$FILE" ]; then echo "Не нашёл файл настроек Caddy ($CFG). Пришлите этот вывод."; exit 1; fi
  UP="127.0.0.1:8010"; [ -n "$CT" ] && UP="$IP:8010"
  if grep -q "^$D " "$FILE"; then
    echo "Адрес $D в Caddy уже есть."
  else
    cp "$FILE" "/root/Caddyfile.backup-$(date +%Y%m%d-%H%M%S)" || { echo "Не удалось сделать копию настроек Caddy."; exit 1; }
    printf '\n# MY HISSOBOT: мини-приложение в Telegram (отдельный адрес, другие сайты не трогает)\n%s {\n\tencode gzip\n\treverse_proxy %s\n}\n' "$D" "$UP" >> "$FILE" \
      || { echo "Файл настроек Caddy только для чтения. Пришлите этот вывод."; exit 1; }
  fi
  if [ -n "$CT" ]; then
    RELOAD="docker exec $CT caddy reload --config $CFG --adapter caddyfile"
  elif systemctl is-active -q caddy 2>/dev/null; then
    RELOAD="systemctl reload caddy"
  else
    RELOAD="caddy reload --config $CFG --adapter caddyfile"
  fi
  if ! $RELOAD >/tmp/caddy-reload.log 2>&1; then
    # вернуть как было
    B=$(ls -t /root/Caddyfile.backup-* | head -1); cat "$B" > "$FILE"; $RELOAD >/dev/null 2>&1
    echo "Caddy не принял настройку, всё вернул как было. Пришлите этот вывод:"; tail -5 /tmp/caddy-reload.log; exit 1
  fi
  sed -i '/^WEB_DOMAIN=/d;/^COMPOSE_PROFILES=/d' .env
  echo "WEB_DOMAIN=$D" >> .env
  docker compose up -d 2>&1 | tail -1
  echo "Жду сертификат (до минуты)..."
  for i in $(seq 1 12); do
    sleep 5
    if curl -s --max-time 10 "https://$D/api/health" | grep -q ok; then
      echo "Мини-приложение: https://$D/tma/ — работает. Закройте и откройте Telegram, в боте появится кнопка «📱 Nano»."
      exit 0
    fi
  done
  echo "https пока не отвечает. Через пару минут запустите эту же команду ещё раз; если опять так — пришлите вывод."
  exit 1
fi

# ---------- порты держит nginx ----------
if ! ss -ltnp '( sport = :80 or sport = :443 )' | grep -q nginx; then
  echo "Порты 80/443 держит не Caddy и не nginx. Пришлите этот вывод:"; ss -ltnp '( sport = :80 or sport = :443 )'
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
