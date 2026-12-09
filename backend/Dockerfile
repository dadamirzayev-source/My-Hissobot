FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -r -u 1001 app && mkdir -p /app/media && chown app /app/media
USER app
EXPOSE 8000
# Сначала миграции, потом сервер (API + бот в одном процессе)
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn hissobot.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
