FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir uv
COPY . /app
RUN uv sync --frozen --no-dev || uv sync --no-dev

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
# SERVICE: local_experience | flights_stay | budget_reconciler | concierge
ENV SERVICE=concierge
CMD ["sh", "-c", "uv run uvicorn ${SERVICE}.a2a_app:app --host 0.0.0.0 --port 8000"]
