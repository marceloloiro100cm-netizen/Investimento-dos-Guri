# S27: imagem base travada pelo digest; o Dependabot abre PR quando sair uma nova.
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
# S27: versões exatas com hash (gerado por scripts/travar_dependencias.py)
COPY requirements-lock.txt /app/requirements-lock.txt
RUN pip install --no-cache-dir --no-deps --require-hashes -r requirements-lock.txt

COPY . /app

# Roda sem root e com o código somente leitura.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin guri \
    && chmod -R a-w /app
USER 10001

# Brasília: datas de DARF, proventos e nome do backup no fuso do investidor
ENV TZ=America/Sao_Paulo \
    PORT=8080
CMD ["sh", "-c", "exec uvicorn main:fabrica --factory --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --no-server-header --no-access-log"]
