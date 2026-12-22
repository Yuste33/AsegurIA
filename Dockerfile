# Una sola imagen para todos los servicios.
# Lo que cambia entre servicios es el "command" de compose.yaml.
ARG PYTHON_VERSION=3.11.9
FROM docker.io/library/python:${PYTHON_VERSION}-slim

WORKDIR /app

# Certificados corporativos: deja los .crt (formato PEM) en ./certs.
# Si no hay proxy corporativo, la carpeta puede estar vacia, pero debe existir.
COPY certs/ /usr/local/share/ca-certificates/
RUN update-ca-certificates

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    GRPC_DEFAULT_SSL_ROOTS_FILE_PATH=/etc/ssl/certs/ca-certificates.crt

# Dependencias antes que el codigo, para aprovechar la cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY ui/ ./ui/

# Usuario sin privilegios, propietario solo de las carpetas donde se escribe.
# El enlace guarda checkpoints.db en el volumen /app/var sin tocar el codigo.
RUN useradd --create-home appuser \
    && mkdir -p /app/var /app/chroma_db \
    && ln -s /app/var/checkpoints.db /app/checkpoints.db \
    && chown -R appuser:appuser /app/var /app/chroma_db
USER appuser