# Kuhu's server.  Build from the project folder:  docker compose -f deploy/compose.yaml up --build
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 PORT=8000 KUHU_DATABASE=/data/kuhu.db
WORKDIR /kuhu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && useradd --system --uid 10001 --no-create-home kuhu \
 && install -d -o kuhu -g nogroup -m 700 /data
COPY app ./app
USER kuhu
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=4s --start-period=10s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]
CMD ["python", "-m", "app"]
