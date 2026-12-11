FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml ./
COPY mosaic ./mosaic
RUN pip install --no-cache-dir .

# The cache lives in /data so it survives rebuilds.
ENV CACHE_PATH=/data/cache.duckdb
VOLUME ["/data"]

EXPOSE 8000
CMD ["uvicorn", "mosaic.api:app", "--host", "0.0.0.0", "--port", "8000"]
