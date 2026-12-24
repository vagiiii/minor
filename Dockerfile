FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends espeak-ng && rm -rf /var/lib/apt/lists/*
RUN groupadd --system tracedf && useradd --system --gid tracedf --home-dir /nonexistent --shell /usr/sbin/nologin tracedf
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt
COPY --chown=tracedf:tracedf . /app/minor
RUN mkdir -p /data/db /data/quarantine /evidence && chown -R tracedf:tracedf /data /evidence
USER tracedf
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["gunicorn", "--bind=0.0.0.0:8000", "--workers=1", "--threads=4", "--timeout=60", "--access-logfile=-", "--error-logfile=-", "minor.wsgi:app"]
