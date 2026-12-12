FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY task3-meeting-to-scope /app/task3-meeting-to-scope
WORKDIR /app/task3-meeting-to-scope

ENV TASK3_PORT=8003
EXPOSE 8003
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8003}"]
