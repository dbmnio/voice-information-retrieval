# Dockerfile for Airport Operations Voice Agent (v1.0 API)
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    ffmpeg \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY airport_agent.py .
COPY united_airlines_normalized.db .

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV LIVEKIT_URL=ws://livekit:7880
ENV LIVEKIT_API_KEY=devkey
ENV LIVEKIT_API_SECRET=secret

# Run the agent
CMD ["python", "airport_agent.py", "start"]