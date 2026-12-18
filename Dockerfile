FROM node:22-bookworm-slim AS dashboard
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src/ ./src/
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /opt/aqualab
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MALLOC_ARENA_MAX=2 PORT=10000
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY test-images/ ./test-images/
COPY backend/app/ ./app/
COPY backend/hosted.py ./
COPY vision/server.py vision/debris.onnx vision/debris.sha256 ./vision/
COPY --from=dashboard /ui/dist/ ./web/
USER 10001:10001
EXPOSE 10000
CMD ["python", "hosted.py"]
