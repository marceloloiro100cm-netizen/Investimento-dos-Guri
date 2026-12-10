FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

# Roda sem root e com o código somente leitura.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin guri \
    && chmod -R a-w /app
USER 10001

# Brasília: datas de DARF, proventos e nome do backup no fuso do investidor
ENV TZ=America/Sao_Paulo \
    PORT=8080
CMD ["sh", "-c", "exec uvicorn main:fabrica --factory --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --no-server-header --no-access-log"]
