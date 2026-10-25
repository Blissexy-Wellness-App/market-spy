FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 VIDEO_STUDIO_DB=/var/lib/studio/studio.sqlite3 PORT=8000
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=bind,target=/build-context \
    if [ -d /build-context/.wheels ]; then \
      pip install --no-cache-dir --no-index --find-links=/build-context/.wheels -r requirements.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi \
    && useradd --uid 10001 --create-home studio
COPY app.py auth.py manage.py serve.py ./
COPY static ./static
RUN chmod -R a+rX /app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/healthz',timeout=3)"
CMD ["python", "serve.py"]
