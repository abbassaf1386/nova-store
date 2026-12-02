# --- build stage: wheels are compiled here so the runtime image carries no compiler ---
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1
WORKDIR /wheels
COPY requirements.txt .
RUN pip wheel --wheel-dir /wheels -r requirements.txt

# --- runtime stage ---
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY --from=build /wheels /wheels
COPY requirements.txt .
RUN pip install --no-index --find-links=/wheels -r requirements.txt && rm -rf /wheels
COPY . .
# Run as an unprivileged user: a bug in the app must not mean root inside the container.
RUN chmod +x docker-entrypoint.sh \
    && useradd --system --uid 10001 nova \
    && mkdir -p /app/staticfiles /data/media \
    && chown -R nova:nova /app /data
USER nova
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python /app/scripts/healthcheck.py
ENTRYPOINT ["/app/docker-entrypoint.sh"]
