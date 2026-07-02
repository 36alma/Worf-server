FROM python:3.14-slim

WORKDIR /app

# libmagic a fájl content-sniffeléshez (python-magic), és nem-root user létrehozása.
RUN apt-get update && apt-get install -y --no-install-recommends libmagic1 \
    && rm -rf /var/lib/apt/lists/* \
    && adduser --system --no-create-home --uid 10001 worf

COPY app/requirements.txt /app/requirements.txt

RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=worf:worf app/ /app/

# A logkönyvtárnak írhatónak kell lennie a worf user számára.
# A compose /var/log/worf host-mountot köt ide; a host oldalon a 10001 uid-nek
# írásjogot kell adni (pl. chown -R 10001 /var/log/worf).
RUN mkdir -p /var/log/worf && chown -R worf /var/log/worf

USER worf

EXPOSE ${APP_PORT}

CMD ["/bin/bash", "-c", "python main.py"]
