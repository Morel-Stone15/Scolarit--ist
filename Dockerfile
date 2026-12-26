# ═══════════════════════════════════════════════════════════════════════════
#  IST Diplômes — Image de production pour https://ist-ga.com
#  Étape 1 : build du site web de vérification (Vite)
#  Étape 2 : API FastAPI qui sert aussi le site web à la racine du domaine
# ═══════════════════════════════════════════════════════════════════════════

FROM node:20-slim AS web-build
WORKDIR /build
COPY shared ./shared
COPY web/package.json web/package-lock.json* ./web/
RUN cd web && (npm ci --no-audit --no-fund || npm install --no-audit --no-fund)
COPY web ./web
ENV VITE_API_BASE_URL=/api/v1
ENV VITE_APK_DOWNLOAD_URL=/downloads/ist-verifier.apk
RUN cd web && npm run build


FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Africa/Libreville

WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY backend ./backend
COPY --from=web-build /build/web/dist ./web/dist

# Données persistantes (base SQLite, PDF, QR codes, clé de chiffrement)
RUN mkdir -p /data/media
VOLUME ["/data"]

ENV DATABASE_URL=sqlite:////data/ist_diplomes.db \
    MEDIA_DIR=/data/media \
    WEB_DIST_DIR=/app/web/dist \
    VERIFY_BASE_URL=https://ist-ga.com \
    ALLOWED_ORIGINS=https://ist-ga.com,https://www.ist-ga.com,https://api.ist-ga.com \
    PUBLIC_DOCS=false

WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/api/v1/health',timeout=4)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --workers 1"]
