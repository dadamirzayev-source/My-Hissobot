#!/usr/bin/env bash
# Установка MY HISSOBOT на Ubuntu. Запускать от root:  bash /opt/my-hissobot/deploy/install.sh
# Ничего не удаляет и не трогает другие программы на сервере.
set -euo pipefail

APP_DIR=/opt/my-hissobot
PORT=8010

if ss -ltn | grep -q ":$PORT "; then
  if ! systemctl is-active --quiet hissobot; then
    echo "Порт $PORT занят другой программой. Остановлено." >&2
    exit 1
  fi
fi

apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip git >/dev/null

id hissobot >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin -d "$APP_DIR" hissobot

cd "$APP_DIR"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")
  sed -i "s/^SECRET_KEY=.*/SECRET_KEY=$KEY/" .env
  sed -i "s#^DATABASE_URL=.*#DATABASE_URL=sqlite:///$APP_DIR/hissobot.db#" .env
fi
chmod 600 .env
chown -R hissobot:hissobot "$APP_DIR"

cp deploy/hissobot.service /etc/systemd/system/hissobot.service
systemctl daemon-reload
systemctl enable --now hissobot
sleep 3
systemctl restart hissobot
sleep 3

echo
echo "===== РЕЗУЛЬТАТ ====="
systemctl is-active hissobot && echo "Служба hissobot работает"
curl -s -o /dev/null -w "Веб-страница: HTTP %{http_code}\n" http://127.0.0.1:$PORT/login || true
echo "Осталось заполнить: nano $APP_DIR/.env  (BOT_TOKEN, BOT_USERNAME, OWNER_TELEGRAM_IDS, OWNER_PASSWORD)"
echo "Потом: systemctl restart hissobot"
