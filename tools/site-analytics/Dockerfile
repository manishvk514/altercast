FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Free IP-to-location databases (DB-IP lite, CC BY 4.0), this month's or last month's.
RUN mkdir -p /app/geo && cd /app/geo && for db in city asn; do \
      for m in $(date +%Y-%m) $(date -d "$(date +%Y-%m-15) -1 month" +%Y-%m); do \
        curl -fsSL "https://download.db-ip.com/free/dbip-$db-lite-$m.mmdb.gz" -o $db.mmdb.gz && break; done; \
      gunzip -f $db.mmdb.gz || true; done; ls -la /app/geo
COPY --chown=user . /app
USER user
ENV HOME=/home/user
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860", "--proxy-headers", "--forwarded-allow-ips", "*"]
