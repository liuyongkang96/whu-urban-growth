FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgdal-dev libgeos-dev libproj-dev libxml2-dev libxslt1-dev gcc g++ \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY services/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY services/ /app/services/
ENV PYTHONPATH=/app/services \
    GRID_PATH=/app/data/derived/grid.geojson \
    PREDICTIONS_PATH=/app/model/out/predictions.csv
EXPOSE 5000
CMD ["waitress-serve", "--listen=0.0.0.0:5000", "app:application"]
