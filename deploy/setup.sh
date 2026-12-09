#!/usr/bin/env bash
# Настройка MY HISSOBOT: токен бота, ваш Telegram ID, пароль. Запуск: bash /opt/my-hissobot/deploy/setup.sh
set -euo pipefail
APP_DIR=/opt/my-hissobot
cd "$APP_DIR"

git config core.sshCommand "ssh -i /root/.ssh/hissobot_deploy -o StrictHostKeyChecking=accept-new" || true

echo "Вставьте токен бота от @BotFather и нажмите Enter (символы не видны):"
read -rs BOT_TOKEN; echo
echo "Имя бота без @ (например my_hissobot_bot):"
read -r BOT_USERNAME
echo "Ваш Telegram ID (цифры, от @userinfobot):"
read -r OWNER_ID
echo "Придумайте пароль для входа в APK (символы не видны):"
read -rs OWNER_PASSWORD; echo

IP=$(curl -s -4 --max-time 5 https://ifconfig.me || hostname -I | awk '{print $1}')

BOT_TOKEN="$BOT_TOKEN" BOT_USERNAME="${BOT_USERNAME#@}" OWNER_ID="$OWNER_ID" OWNER_PASSWORD="$OWNER_PASSWORD" IP="$IP" \
python3 - <<'PY'
import os, re
path = ".env"
text = open(path, encoding="utf-8").read()
values = {
    "BOT_TOKEN": os.environ["BOT_TOKEN"].strip(),
    "BOT_USERNAME": os.environ["BOT_USERNAME"].strip(),
    "OWNER_TELEGRAM_IDS": os.environ["OWNER_ID"].strip(),
    "OWNER_PASSWORD": os.environ["OWNER_PASSWORD"],
    "HOST": "0.0.0.0",
    "PUBLIC_URL": f"http://{os.environ['IP'].strip()}:8010",
}
for k, v in values.items():
    line = f"{k}={v}"
    if re.search(rf"^{k}=.*$", text, flags=re.M):
        text = re.sub(rf"^{k}=.*$", lambda m: line, text, flags=re.M)
    else:
        text += "\n" + line + "\n"
open(path, "w", encoding="utf-8").write(text)
PY
chown hissobot:hissobot .env && chmod 600 .env

if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 8010/tcp >/dev/null
fi

cp deploy/hissobot.service /etc/systemd/system/hissobot.service
systemctl daemon-reload
systemctl restart hissobot
sleep 4
echo
echo "===== ГОТОВО ====="
systemctl is-active hissobot && echo "Служба работает"
curl -s -o /dev/null -w "Веб: HTTP %{http_code}\n" http://127.0.0.1:8010/login || true
journalctl -u hissobot -n 30 --no-pager | grep -qi "Start polling" && echo "Бот запущен" || echo "Бот: проверьте токен (journalctl -u hissobot -n 30)"
echo "Адрес для APK: http://$IP:8010"
