#!/usr/bin/env bash
# Восстановить ВСЕ данные из копии, которую бот прислал в Telegram (файл nano-energy-backup-....json.gz).
# 1) Поставьте программу как обычно (deploy/v2.sh) и заполните .env (токен бота, пароли — их в копии нет).
# 2) Загрузите файл копии на сервер, например в /root/backup.json.gz
# 3) Запуск от root:  bash /opt/my-hissobot/deploy/restore.sh /root/backup.json.gz
# Внимание: текущие данные на сервере заменятся данными из копии.
set -euo pipefail
FILE="${1:?Укажите файл копии: bash restore.sh /root/backup.json.gz}"
cd /opt/my-hissobot
docker compose cp "$FILE" app:/tmp/restore.json.gz
docker compose exec -T app python -m hissobot.services.backup restore /tmp/restore.json.gz
docker compose restart app >/dev/null
echo "Готово. Фото товаров и чеков — из архивов photos-....zip: распакуйте в том media (docker compose cp папка/. app:/app/media/)."
