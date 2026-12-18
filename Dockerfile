FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY coordinator coordinator
COPY scripts scripts
COPY data data
ENV HOST=0.0.0.0 PORT=8000 COORDINATOR_DB=/data/coordinator.db PYTHONUNBUFFERED=1
EXPOSE 8000
# Loading the sample tasks is safe to repeat: papers already in the database are skipped.
CMD ["sh", "-c", "python scripts/seed.py data/sample_tasks.json \"$COORDINATOR_DB\" && exec python -m coordinator.server"]
