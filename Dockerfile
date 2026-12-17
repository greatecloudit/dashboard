# MACPL Dashboard image: a Streamlit app on port 8501.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run as a non-root user.
RUN useradd --create-home appuser
USER appuser

EXPOSE 8501
# STREAMLIT_SERVER_BASE_URL_PATH (e.g. "sales-dashboard") moves the app under
# that path; the health URL moves with it.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import os, urllib.request; p=os.environ.get('STREAMLIT_SERVER_BASE_URL_PATH','').strip('/'); urllib.request.urlopen('http://localhost:8501/' + (p + '/' if p else '') + '_stcore/health')" || exit 1

CMD ["streamlit", "run", "main.py", \
     "--server.port=8501", "--server.address=0.0.0.0", \
     "--server.headless=true", "--browser.gatherUsageStats=false"]
