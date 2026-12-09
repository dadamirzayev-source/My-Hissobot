#!/usr/bin/env bash
# Обновление MY HISSOBOT. Запуск: bash /opt/my-hissobot/deploy/update.sh
set -uo pipefail
cd /opt/my-hissobot
git config --global --add safe.directory /opt/my-hissobot 2>/dev/null
git config core.sshCommand "ssh -i /root/.ssh/hissobot_deploy -o StrictHostKeyChecking=accept-new"
git pull -q
.venv/bin/pip install -q -r requirements.txt
cp deploy/hissobot.service /etc/systemd/system/hissobot.service
systemctl daemon-reload
systemctl restart hissobot
echo "Жду запуска..."
for i in $(seq 1 20); do
  sleep 2
  code=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8010/login)
  [ "$code" = "200" ] && break
done
echo
echo "===== ПРОВЕРКА ====="
echo "Веб: HTTP $code"
sleep 3
if journalctl -u hissobot --since "-2min" --no-pager | grep -q "Start polling"; then
  echo "Бот: работает"
else
  echo "Бот: НЕ запущен. Последние строки лога:"
  journalctl -u hissobot -n 12 --no-pager -o cat | grep -v -i token | tail -12
fi
