FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BREATHSEE_HOST=0.0.0.0 BREATHSEE_DB_PATH=/data/breathsee.sqlite3
WORKDIR /app
COPY breathsee_aqi ./breathsee_aqi
COPY app ./app
RUN mkdir -p /data
EXPOSE 8000
CMD ["python", "-m", "breathsee_aqi.api"]

