# Panchanga API Engine: HTTP API image (FastAPI + Uvicorn, Swiss Ephemeris via PySwissEph).
# PySwissEph ships a manylinux wheel for Python 3.11, so no compiler is needed.
FROM python:3.11-slim
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir --only-binary=pyswisseph ".[api]" \
    && rm -rf /src \
    && useradd --create-home --uid 10001 app
WORKDIR /home/app
USER app
ENV PORT=8000 PYTHONUNBUFFERED=1
EXPOSE 8000
# Render and most hosts pass the port in $PORT and terminate HTTPS in front of the container.
CMD ["sh", "-c", "exec uvicorn panchanga.api:app --host 0.0.0.0 --port \"$PORT\" --proxy-headers --forwarded-allow-ips '*'"]
