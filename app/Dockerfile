FROM python:3.13-slim 
WORKDIR /app

# libmagic + WeasyPrint (jegyzőkönyv PDF export) + Tesseract OCR (jegyzőkönyv
# import, szkennelt PDF-ek) natív függőségei + non-root user
RUN apt-get update && apt-get install -y --no-install-recommends \
    libmagic1 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libcairo2 \
    libffi-dev \
    shared-mime-info \
    tesseract-ocr \
    tesseract-ocr-hun \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --no-create-home --uid 10001 worf \
    && mkdir -p /var/log/worf /export \
    && chown worf:worf /export \
    && chmod 700 /export \
    && chown worf:worf /var/log/worf \
    && chmod 755 /var/log/worf \
    && mkdir -p /etc/worf/ssl \
    && chown worf:worf /etc/worf/ssl \
    && chmod 700 /etc/worf/ssl \
    && chown worf:worf /var/cache/fontconfig \
    && chmod 755 /var/cache/fontconfig

COPY app/requirements.txt /app/requirements.txt

RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=worf:worf app/ /app/

USER worf

EXPOSE ${APP_PORT}

CMD ["python", "main.py"]