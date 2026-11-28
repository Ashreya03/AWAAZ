FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 awaaz \
    && useradd --system --uid 10001 --gid awaaz --home-dir /app --shell /usr/sbin/nologin awaaz \
    && mkdir -p /data/uploads \
    && chown -R awaaz:awaaz /data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=awaaz:awaaz . .
RUN chmod 0555 /app/start.sh

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=45s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).read()"
CMD ["/app/start.sh"]
