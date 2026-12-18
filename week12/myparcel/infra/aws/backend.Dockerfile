# MyParcel backend image for App Runner.
#
# Build from the project root so backend, partner_scout and fixtures share one image:
#   docker build -f infra/aws/backend.Dockerfile -t myparcel-backend:<tag> .
#
# The database lives on the container's ephemeral filesystem. This is a stateless
# demo image, not durable production storage. See infra/aws/README.md.

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=demo \
    DEMO_DATE=2026-11-20 \
    DATABASE_URL=sqlite:////tmp/myparcel.db \
    SCOUT_SENT_DIR=/tmp/mock-sent \
    SCOUT_USE_LLM=0

WORKDIR /app

RUN useradd --create-home --uid 10001 app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN python -m pip install --upgrade pip && python -m pip install -r /app/backend/requirements.txt

COPY backend/ /app/backend/
COPY partner_scout/ /app/partner_scout/
# Only the fixtures the backend actually reads. Contracts, ledgers, correspondence and
# other Private Assistant material stay on the laptop and never enter the image.
COPY fixtures/seed/ /app/fixtures/seed/
COPY fixtures/partner-websites/ /app/fixtures/partner-websites/
COPY fixtures/simulated-emails/inbox.json /app/fixtures/simulated-emails/inbox.json
COPY infra/aws/entrypoint.sh /app/entrypoint.sh

RUN chmod 0755 /app/entrypoint.sh && chown -R app:app /app

USER app

EXPOSE 8000

# The entrypoint seeds the ephemeral database with APP_ENV=development, then serves with
# the runtime APP_ENV=demo so /api/dev/* is refused and OpenAPI docs are disabled.
CMD ["/app/entrypoint.sh"]
