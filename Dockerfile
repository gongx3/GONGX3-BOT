FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY bot.py config.py youtube.py storage.py fastdns.py ./
COPY channels.json ./

RUN mkdir -p /app/data /app/logs

CMD ["python", "-u", "bot.py"]
