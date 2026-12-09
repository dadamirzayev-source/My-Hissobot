#!/usr/bin/env bash
# Переход на MY HISSOBOT 2.0 (Docker). Запуск от root:  bash /opt/my-hissobot/deploy/v2.sh
# Старая версия не удаляется: её база и файлы остаются. Вернуться назад:  bash /opt/my-hissobot/deploy/v1-back.sh
set -euo pipefail
cd /opt/my-hissobot

if ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1; then
  echo "Ставлю Docker (1-3 минуты)..."
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io docker-compose-v2 >/dev/null
  systemctl enable --now docker >/dev/null 2>&1 || true
fi

touch .env
grep -q '^POSTGRES_PASSWORD=.\+' .env || {
  sed -i '/^POSTGRES_PASSWORD=/d' .env
  echo "POSTGRES_PASSWORD=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32)" >> .env
}
grep -q '^APP_PORT=' .env || echo "APP_PORT=8010" >> .env
# Старый адрес для ссылок больше не нужен: фото отдаются по адресу сервера
sed -i '/^PUBLIC_URL=/d' .env
for k in BOT_TOKEN OWNER_TELEGRAM_IDS OWNER_PASSWORD; do
  grep -q "^$k=.\+" .env || { echo "В файле .env не заполнено $k. Остановлено."; exit 1; }
done

echo "Останавливаю старую версию (бот не может работать в двух местах сразу)..."
systemctl disable --now hissobot >/dev/null 2>&1 || true

echo "Собираю и запускаю новую версию (первый раз 3-5 минут)..."
docker compose up -d --build --quiet-pull 2>&1 | tail -3

echo "Жду запуска..."
code=000
for i in $(seq 1 40); do
  sleep 3
  code=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8010/api/health || true)
  [ "$code" = "200" ] && break
done
echo
echo "===== ПРОВЕРКА ====="
if [ "$code" = "200" ]; then echo "Сервер: работает"; else echo "Сервер: НЕ отвечает"; fi
if docker compose logs app 2>/dev/null | grep -q "Start polling"; then
  echo "Бот: работает"
else
  echo "Бот: НЕ запущен. Последние строки лога:"
  docker compose logs --tail 15 app 2>/dev/null | grep -v -i token
fi
