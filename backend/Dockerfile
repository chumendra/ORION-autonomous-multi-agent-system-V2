FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --gid 10001 orion && \
    useradd --uid 10001 --gid 10001 --create-home orion

COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY app ./app
RUN mkdir -p /app/artifacts && chown -R orion:orion /app

USER orion

EXPOSE 8080

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
