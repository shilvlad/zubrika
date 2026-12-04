FROM python:3.13-slim-bookworm AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app app
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade 'setuptools>=78.1.1' && pip install --no-cache-dir -r requirements.txt && pip check
COPY app/ app/
COPY alembic.ini .
COPY migrations/ migrations/
USER 10001:10001
EXPOSE 8000
FROM base AS test
COPY tests/ tests/
RUN python -m unittest discover -s tests -v
FROM base AS runtime
LABEL org.opencontainers.image.source="https://github.com/shilvlad/zubrika"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log"]
