FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    DASHBOARD_HOST=0.0.0.0 \
    RUN_INGESTOR_IN_WEB=true

RUN apt-get update && apt-get install -y --no-install-recommends \
    gnuplot-nox \
    texlive-latex-base \
    texlive-latex-recommended \
    texlive-fonts-recommended \
    cm-super \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "python -m uvicorn platform.dasbor.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
