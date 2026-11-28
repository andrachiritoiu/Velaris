FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.p1.txt .
RUN python -m pip install --no-cache-dir -r requirements.p1.txt \
    && install -d -o 10001 -g 10001 /var/lib/orbitalshield

COPY main.py .
COPY api/ api/
COPY models/ models/
COPY orchestration/ orchestration/

USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
