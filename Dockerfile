FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Default: rebuild the dataset offline, validate it, score baselines and write out/report.html
CMD ["python", "-m", "routesight", "demo"]
