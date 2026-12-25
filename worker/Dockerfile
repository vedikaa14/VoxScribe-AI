FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY worker/requirements.txt /app/requirements.txt
RUN printf 'setuptools<81\nwheel\n' > /tmp/pip-constraints.txt \
    && PIP_CONSTRAINT=/tmp/pip-constraints.txt pip install --no-cache-dir -r /app/requirements.txt

COPY shared/ /app/shared/
COPY worker/app/ /app/app/
COPY backend/app/core/ /app/app/core/
COPY backend/app/db/ /app/app/db/

CMD ["python", "-m", "app.main"]
