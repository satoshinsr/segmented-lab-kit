FROM python:3.12-alpine

WORKDIR /app
COPY common/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common/mqtt_client.py sensor_sim/sensor_sim.py ./

USER nobody
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "sensor_sim.py"]
