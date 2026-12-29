FROM python:3.13-slim

RUN pip install --no-cache-dir uv \
    && useradd --system --uid 1001 --home-dir /home/app --create-home app \
    && mkdir -p /var/log/chilman \
    && chown app:app /var/log/chilman

COPY backend /app/backend
WORKDIR /app/backend
RUN uv sync --locked --no-dev \
    && chown -R app:app /app

USER app
EXPOSE 8000
CMD ["uv", "run", "uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
