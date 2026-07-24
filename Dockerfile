FROM python:3.12-slim

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV CACHE_TTL_SECONDS=300 \
    FETCH_TIMEOUT_SECONDS=5.0 \
    MAX_CONCURRENT_AUDITS=20 \
    RATE_LIMIT_REQUESTS=30 \
    RATE_LIMIT_WINDOW_SECONDS=60

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
