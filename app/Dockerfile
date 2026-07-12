FROM python:3.13-slim 
WORKDIR /app

# libmagic + non-root user
RUN apt-get update && apt-get install -y --no-install-recommends libmagic1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --no-create-home --uid 10001 worf \
    && mkdir -p /var/log/worf \
    && chown worf:worf /var/log/worf \
    && chmod 755 /var/log/worf

COPY app/requirements.txt /app/requirements.txt

RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY --chown=worf:worf app/ /app/

USER worf

EXPOSE ${APP_PORT}

CMD ["python", "main.py"]