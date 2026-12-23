# syntax=docker/dockerfile:1

# Production image for Render (and any single-origin Docker host).
# It builds the React frontend and serves it from the FastAPI API on the same
# origin. The auth cookies and the CSRF double-submit check need one origin.

FROM node:24-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Empty base URL: the browser calls the API on the same origin.
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    FRONTEND_DIST_DIR=/app/frontend_dist

WORKDIR /app

# OpenCV shared libraries (used by the detection preprocessor).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/pyproject.toml ./
COPY backend/app ./app
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic

# Install CPU-only PyTorch first so the image does not pull CUDA libraries.
RUN pip install --upgrade pip \
    && pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision \
    && pip install .

# YOLO11n weights are not committed. Download them and verify the checksum
# documented in ml/models/README.md. Untrainable classes stay unsupported.
ARG YOLO_WEIGHTS_URL=https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
ARG YOLO_WEIGHTS_SHA256=0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1
RUN mkdir -p /app/models \
    && python -c "import hashlib, urllib.request; url='${YOLO_WEIGHTS_URL}'; path='/app/models/yolo11n.pt'; urllib.request.urlretrieve(url, path); digest=hashlib.sha256(open(path, 'rb').read()).hexdigest(); assert digest == '${YOLO_WEIGHTS_SHA256}', 'YOLO weight checksum mismatch: ' + digest"

COPY --from=frontend /web/dist ./frontend_dist
COPY deploy/render-start.sh ./render-start.sh
RUN chmod +x ./render-start.sh && mkdir -p /app/uploads

EXPOSE 8000
CMD ["sh", "/app/render-start.sh"]
