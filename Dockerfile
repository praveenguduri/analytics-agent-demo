FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

COPY config ./config
COPY mappings ./mappings
COPY migrations ./migrations
COPY ontology ./ontology
COPY scripts ./scripts
COPY northwind.sql ./

EXPOSE 8000

CMD ["sh", "-c", "python scripts/bootstrap.py && python -m northwind_agent"]
