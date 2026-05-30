FROM python:3.11-slim

# Install system dependencies needed for Python packages or Playwright if used
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy dependency list and install them
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application files
COPY . .

# Expose the port your app typically runs on (Render defaults to 10000 or 8080)
EXPOSE 8080

# Command to run your app via Gunicorn (WSGI)
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "4", "--threads", "2", "--timeout", "120", "wsgi:app"]
