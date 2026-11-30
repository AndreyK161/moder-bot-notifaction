FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY bot.py ./
COPY moder_notification/ ./moder_notification/

CMD ["python", "bot.py"]
