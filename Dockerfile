# Same image is used for the Cloud Run service, the migrate job and docker compose.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLASK_APP=wsgi \
    PORT=8080

WORKDIR /srv

# requirements first so docker can cache this layer
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY wsgi.py .

# don't run as root
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8080

# gunicorn listens on all interfaces inside the container. what's reachable
# from outside depends on cloud run / the ports in docker-compose.
# timeout 0 because cloud run has its own request timeout
CMD exec gunicorn --bind ":${PORT}" --workers 2 --threads 4 --timeout 0 --access-logfile - wsgi:app
