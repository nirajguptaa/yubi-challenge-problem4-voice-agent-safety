FROM python:3.12.7-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# pinned test-runner dependencies (the engine itself is standard library only)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# default: end-to-end run on generated sample data (about 20 seconds)
CMD ["python", "-m", "voiceaudit", "run"]
