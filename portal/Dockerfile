# The portal and the drawkit engine in one image. Build from the repository root:
#   docker build -f portal/Dockerfile -t adu-portal .
#   docker run -p 8000:8000 -e ADMIN_TOKEN=change-me -e WORKER_IN_PROCESS=1 -v adu-data:/data adu-portal
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8000
WORKDIR /srv
COPY requirements.txt ./requirements.txt
COPY portal/requirements.txt ./portal/requirements.txt
RUN pip install --no-cache-dir -r portal/requirements.txt
COPY drawkit ./drawkit
COPY fonts ./fonts
COPY run.py permit.py ./
COPY portal ./portal
RUN useradd -r -u 10001 app && mkdir -p /data && chown app /data
USER app
WORKDIR /srv/portal
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/health'%os.environ.get('PORT','8000'))"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
