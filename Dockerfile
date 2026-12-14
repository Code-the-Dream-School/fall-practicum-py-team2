FROM python:3.11-slim

WORKDIR /app

# Install dependencies first, so Docker can reuse this step when only code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the app
COPY services/pipeline/src/streamlit_app.py .

# Streamlit's default port
EXPOSE 8501

# Start the app and listen for outside connections
ENTRYPOINT ["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]