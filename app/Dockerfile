FROM python:3.14-slim

WORKDIR /app

COPY app/requirements.txt /app/requirements.txt

RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY app/ /app/

EXPOSE ${APP_PORT}

CMD ["/bin/bash", "-c", "python main.py"]