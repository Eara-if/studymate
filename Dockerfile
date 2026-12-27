FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /srv/study
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STUDYMATE_PUBLIC=1 PORT=10000
COPY backend/requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt && useradd --create-home --uid 10001 study
COPY backend/alembic.ini ./
COPY backend/migrations/ ./migrations/
COPY backend/app/ ./app/
COPY backend/scripts/weekly_demo_online.py ./scripts/weekly_demo_online.py
COPY --from=web /web/dist ./public
USER study
EXPOSE 10000
CMD ["python", "-m", "app.launch"]
