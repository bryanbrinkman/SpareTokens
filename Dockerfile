FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY coordinator coordinator
COPY scripts scripts
COPY data data
ENV HOST=0.0.0.0 PORT=8000 COORDINATOR_DB=/data/coordinator.db PYTHONUNBUFFERED=1
EXPOSE 8000
# Both loading steps are safe to repeat: papers and prepared mission candidates already in the
# database are skipped and never overwritten. Loading a candidate does not open it to volunteers.
CMD ["sh", "-c", "python scripts/seed.py data/sample_tasks.json \"$COORDINATOR_DB\" && python scripts/missions.py load && exec python -m coordinator.server"]
