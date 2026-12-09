# MY HISSOBOT

Учёт товара и долгов клиентов в долларах и сумах.

- **Telegram-бот**: меню владельца (клиенты, «дал товар», «получил деньги/товар», итоги, курс) и меню клиента (свой долг, история, подтверждение получения товара).
- **APK для Android** и **веб-программа**: клиенты, категории и товары, партии из Китая (закупка, карго, себестоимость, маржа), прибыль, курс.
- **Курс ЦБ Узбекистана** загружается автоматически каждые 3 часа, можно задать вручную.
- Долг клиента ведётся **отдельно в USD и отдельно в сумах**. Каждая операция хранит курс ЦБ на свой день.

Бот, веб и APK работают с одной базой данных на вашем сервере.

## Установка на сервер (Ubuntu)

```bash
sudo apt update && sudo apt install -y python3-venv git nginx
sudo useradd -r -m -d /opt/my-hissobot hissobot
sudo -u hissobot git clone https://github.com/dadamirzayev-source/my-hissobot /opt/my-hissobot
cd /opt/my-hissobot
sudo -u hissobot python3 -m venv .venv
sudo -u hissobot .venv/bin/pip install -r requirements.txt
sudo -u hissobot cp .env.example .env
sudo -u hissobot nano .env      # заполните BOT_TOKEN, BOT_USERNAME, OWNER_TELEGRAM_IDS, OWNER_PASSWORD, SECRET_KEY
sudo cp deploy/hissobot.service /etc/systemd/system/
sudo systemctl enable --now hissobot
sudo journalctl -u hissobot -f  # лог
```

`SECRET_KEY` можно получить командой `python3 -c "import secrets; print(secrets.token_hex(32))"`.
Свой Telegram ID можно узнать у бота @userinfobot.

### Адрес для APK и веба

С доменом (рекомендуется, нужен для HTTPS):

```bash
sudo cp deploy/nginx.conf /etc/nginx/sites-available/hissobot   # впишите свой домен
sudo ln -s /etc/nginx/sites-available/hissobot /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx && sudo certbot --nginx -d ВАШ_ДОМЕН
```

После этого в `.env` укажите `PUBLIC_URL=https://ВАШ_ДОМЕН` и перезапустите: `sudo systemctl restart hissobot`.

### Обновление

```bash
cd /opt/my-hissobot && sudo -u hissobot git pull && sudo -u hissobot .venv/bin/pip install -r requirements.txt && sudo systemctl restart hissobot
```

## APK

APK собирается автоматически при каждом изменении. Скачать последнюю версию: https://github.com/dadamirzayev-source/my-hissobot/releases/tag/apk-latest (файл `MY-HISSOBOT.apk`).
При первом запуске приложение спрашивает адрес сервера, например `https://hissobot.example.uz`.

## Как пользоваться

1. В вебе или APK: создайте категории и товары, затем клиентов.
2. На странице клиента есть ссылка для бота: отправьте её клиенту. Клиент открывает её и подключается.
3. Операции вносите в боте (👥 Клиенты → клиент → «Дал товар» / «Получил деньги» / «Получил товар») или в APK.
4. Когда вы даёте товар, клиент получает сообщение и нажимает «✅ Получил» или «❌ Не согласен».
5. Закрытая часть (партии, карго, прибыль) есть только в APK/вебе и видна только вам.

## Разработка

```bash
pip install -r requirements.txt pytest pytest-asyncio
python -m pytest -q
uvicorn app.main:app --reload
```
