FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PORT=8080

WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install . && useradd --create-home --uid 10001 connector

# Niet als root draaien. Tokens komen in /tmp (alleen in deze container).
USER connector
EXPOSE 8080
CMD ["garmin-connector"]
