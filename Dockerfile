# Struk production image: Python 3.12 + OpenSSL 3.5 (ML-DSA-65 receipt seal).
# SQLite + signing keys live on a mounted volume at /data.

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

ARG OPENSSL_VERSION=3.5.5

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential curl ca-certificates perl zlib1g-dev \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL "https://www.openssl.org/source/openssl-${OPENSSL_VERSION}.tar.gz" -o /tmp/openssl.tgz \
 && tar -xzf /tmp/openssl.tgz -C /tmp \
 && cd "/tmp/openssl-${OPENSSL_VERSION}" \
 && ./Configure --prefix=/opt/openssl --openssldir=/opt/openssl/ssl shared zlib \
 && make -j"$(nproc)" \
 && make install_sw \
 && rm -rf /tmp/openssl*

ENV PATH="/opt/openssl/bin:${PATH}" \
    LD_LIBRARY_PATH="/opt/openssl/lib64:/opt/openssl/lib"

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY app ./app
COPY struk ./struk
COPY config ./config
COPY tenants ./tenants
COPY web ./web
COPY scripts/entrypoint.sh /usr/local/bin/entrypoint.sh

RUN pip install --no-cache-dir -e . \
 && chmod +x /usr/local/bin/entrypoint.sh

EXPOSE 8000

CMD ["/usr/local/bin/entrypoint.sh"]
