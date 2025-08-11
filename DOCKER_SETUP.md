# Docker Setup Instructions

## Quick Start

### 1. Build and Run with Docker Compose (Recommended)

```bash
# Build and start the container
docker-compose up --build

# Run in background
docker-compose up -d --build
```

### 2. Access the Application
Open your browser and navigate to: `http://localhost:8000`

### 3. Stop the Container
```bash
# If running in foreground, press Ctrl+C

# If running in background
docker-compose down
```

## Alternative: Using Docker Directly

### Build the Image
```bash
docker build -t voice-assistant .
```

### Run the Container
```bash
docker run -p 8000:8000 \
  -e OPENAI_API_KEY=your_openai_key \
  -v "$(pwd)/united_airlines_normalized.db:/app/united_airlines_normalized.db" \
  voice-assistant
```

## Environment Variables

Make sure your `.env` file contains:
```
OPENAI_API_KEY=your_actual_openai_key
```

Docker Compose will automatically use these values.

## Development Mode

To enable hot-reloading during development, uncomment the volume mounts in `docker-compose.yml`:

```yaml
volumes:
  - ./united_airlines_normalized.db:/app/united_airlines_normalized.db
  - ./main.py:/app/main.py        # Uncomment for development
  - ./index.html:/app/index.html  # Uncomment for development
```

## Troubleshooting

### Container Logs
```bash
# View logs
docker-compose logs -f

# View last 100 lines
docker-compose logs --tail=100
```

### Rebuild Without Cache
```bash
docker-compose build --no-cache
docker-compose up
```

### Check Container Status
```bash
docker ps
```

### Access Container Shell
```bash
docker-compose exec voice-assistant /bin/bash
```

## System Requirements

- Docker Engine 20.10+
- Docker Compose 1.29+
- 2GB RAM minimum
- Microphone access (for browser)
