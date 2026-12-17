FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
WORKDIR /app/backend
# Run as a non-root user; data dirs stay writable for SQLite + uploads.
# For persistence, mount a volume and set EDUSPHERE_DB / EDUSPHERE_UPLOADS
# to paths inside it (see docker-compose.yml).
RUN useradd --create-home edusphere && mkdir -p uploads \
    && chown -R edusphere:edusphere /app
USER edusphere
ENV PORT=5000 PYTHONUNBUFFERED=1
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,os; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','5000')}/api/health\", timeout=4)"
CMD ["gunicorn","-c","gunicorn.conf.py","app:app"]
