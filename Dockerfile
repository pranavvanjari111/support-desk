# Production image: FastAPI serves both the API and the built React app.
FROM node:22-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app app
COPY backend/knowledge knowledge
COPY --from=ui /ui/dist static
RUN useradd --create-home appuser
USER appuser
ENV ENVIRONMENT=production PYTHONUNBUFFERED=1
# One worker on purpose: live events are held in memory.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
