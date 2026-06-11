FROM node:22-alpine AS frontend-build

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src ./src
RUN npm run build


FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NORTHWIND_ASSET_ROOT=/app \
    NORTHWIND_FRONTEND_DIR=/app/frontend/dist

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
COPY --from=frontend-build /frontend/dist ./frontend/dist

EXPOSE 8080

CMD ["python", "-m", "northwind_agent"]
