FROM python:3.14-slim

WORKDIR /app

COPY app/ /app/


# Pip install
RUN pip install --upgrade pip && \
    pip install -r requirements.txt


EXPOSE ${APP_PORT}

CMD ["/bin/bash", "-c", "python -m uvicorn main:app --proxy-headers --forwarded-allow-ips='*' --host 0.0.0.0 --port ${APP_PORT}"]
