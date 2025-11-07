FROM python:3.14-slim
WORKDIR /app
COPY . /app/

RUN pip install --upgrade pip && \
    pip install -r requirements.txt

EXPOSE ${APP_PORT}

CMD ["/bin/bash", "-c", "python -m uvicorn main:app --host 127.0.0.1 --port ${APP_PORT}"]
