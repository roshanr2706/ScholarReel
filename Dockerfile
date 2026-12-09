FROM node:24-bookworm-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json vite.config.ts index.html ./
COPY src ./src
COPY shared ./shared
COPY public ./public
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build
RUN npm prune --omit=dev

FROM node:24-bookworm-slim AS backend
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    PATH=/opt/venv/bin:$PATH DATA_DIR=/data HF_HOME=/models \
    XDG_CACHE_HOME=/models/cache HOME=/tmp NODE_ENV=production \
    OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv python3-dev build-essential pkg-config \
    libcairo2-dev libpango1.0-dev libsndfile1 ffmpeg espeak-ng \
    fonts-cmu fonts-dejavu-core ca-certificates tini \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv
COPY worker/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir torch==2.6.0+cpu --extra-index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r /tmp/requirements.txt
RUN python -m spacy download en_core_web_sm
RUN apt-get update && apt-get install -y --no-install-recommends fonts-jetbrains-mono fonts-comic-neue \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=web /app/node_modules ./node_modules
COPY --from=web /app/dist ./dist
COPY package.json ./
COPY server ./server
COPY src/types.ts ./src/types.ts
COPY src/lib/engine.ts ./src/lib/engine.ts
COPY src/lib/universities.ts ./src/lib/universities.ts
COPY src/lib/uploads.ts ./src/lib/uploads.ts
COPY shared ./shared
COPY worker ./worker
COPY examples ./examples
COPY scripts/mock-deepseek.py ./scripts/mock-deepseek.py
COPY scripts/docker-smoke.py ./scripts/docker-smoke.py
COPY scripts/upload-smoke.mjs ./scripts/upload-smoke.mjs
COPY docker/entrypoint.sh ./docker/entrypoint.sh
RUN sed -i 's/\r$//' docker/entrypoint.sh && chmod +x docker/entrypoint.sh \
    && mkdir -p /data /models && chown -R node:node /data /models
USER node
EXPOSE 3000
HEALTHCHECK --interval=20s --timeout=5s --start-period=30s \
  CMD node -e "fetch('http://127.0.0.1:3000/readyz').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
ENTRYPOINT ["/usr/bin/tini", "--", "/app/docker/entrypoint.sh"]
