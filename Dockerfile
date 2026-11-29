FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UNIPAST_ENV=production \
    UNIPAST_DB_PATH=/app/data/portal.db \
    UNIPAST_UPLOAD_DIR=/app/uploaded_papers \
    PORT=8501

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY QNBANKS1.py ./
COPY ["lib/UNIVERSITIES QNBANK.py", "./lib/"]
COPY .streamlit ./.streamlit

# The database and uploaded papers are created at runtime. On a host without a persistent disk
# (e.g. Render's free plan) they are wiped whenever the service restarts.
RUN useradd --create-home unipast && mkdir -p /app/data /app/uploaded_papers && chown -R unipast /app
USER unipast

EXPOSE 8501
CMD streamlit run QNBANKS1.py --server.port=${PORT} --server.address=0.0.0.0
