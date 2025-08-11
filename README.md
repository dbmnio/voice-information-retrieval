# Sully - Airport Operations Voice Assistant

A real-time voice AI assistant for airport operations staff, built with LiveKit for sub-second latency and production-grade reliability.

## Features

- 🎙️ Real-time voice interaction with <500ms latency
- ✈️ Flight status queries
- 🚜 Equipment location tracking
- 👥 Staff assignment lookup
- 🚪 Gate information
- 📊 Database-backed responses using SQLite

## Quick Start

### Prerequisites

- Docker and Docker Compose installed
- OpenAI API key

### Setup

1. **Clone and configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env and add your OPENAI_API_KEY
   ```

2. **Start all services:**
   ```bash
   ./start.sh
   ```

3. **Access the web interface:**
   Open http://localhost:8080 in your browser

4. **Click "Connect" and start talking!**

## Architecture

```
Browser (WebRTC) ←→ LiveKit Server ←→ Python Agent
                                          ↓
                                    SQLite Database
```

### Components

- **LiveKit Server**: Handles WebRTC connections and audio routing
- **Python Agent**: Processes speech, queries database, generates responses
- **Token Server**: Provides JWT authentication for secure connections
- **Web Interface**: Simple browser-based UI for voice interaction

## Usage Examples

Say any of these phrases after connecting:

- "What's the status of flight UA2406?"
- "What equipment is at gate B1?"
- "Who's on shift right now?"
- "Show me upcoming departures"
- "Who's the cleaning lead for flight UA2096?"
- "What gate is flight UA1357 at?"

## Development

### Run services individually:

**LiveKit Server (local):**
```bash
docker run --rm \
  -p 7880:7880 \
  -p 7881:7881 \
  -p 7882:7882/udp \
  -e LIVEKIT_KEYS="devkey:secret" \
  livekit/livekit-server --dev
```

**Token Server:**
```bash
python token_server.py
```

**Agent Worker:**
```bash
python airport_agent.py start
```

### View logs:
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f agent
docker-compose logs -f web
docker-compose logs -f livekit
```

### Stop services:
```bash
docker-compose down
```

## Configuration

### Environment Variables

See `.env.example` for all configuration options:

- `OPENAI_API_KEY`: Your OpenAI API key (required)
- `LIVEKIT_URL`: LiveKit server URL (default: ws://localhost:7880)
- `LIVEKIT_API_KEY`: LiveKit API key (default: devkey)
- `LIVEKIT_API_SECRET`: LiveKit API secret (default: secret)

### Database

The system uses `united_airlines_normalized.db` SQLite database with tables for:
- Flights
- Gates
- Equipment
- Employees
- Services

## Troubleshooting

### Services won't start
- Check Docker is running: `docker ps`
- Check ports are available: `lsof -i :7880,8080`
- Check logs: `docker-compose logs`

### No audio/microphone issues
- Ensure browser has microphone permissions
- Check browser console for errors (F12)
- Try a different browser (Chrome/Edge recommended)

### Agent not responding
- Check OpenAI API key is valid
- Check agent logs: `docker-compose logs agent`
- Verify database file exists

### Connection errors
- Ensure all services are running: `docker-compose ps`
- Check firewall settings for ports 7880-7882, 8080
- Try accessing http://localhost:8080/health

## Production Deployment

For production deployment:

1. Use proper SSL certificates
2. Set secure API keys in environment
3. Use LiveKit Cloud or self-hosted LiveKit with proper configuration
4. Enable monitoring and logging
5. Set up proper database backups

See `IMPLEMENTATION_PLAN.md` for detailed production deployment guide.

## Tech Stack

- **LiveKit**: Real-time communication framework
- **OpenAI**: Whisper (STT), GPT-4o-mini (LLM), TTS
- **Python**: Agent implementation
- **FastAPI**: Token server
- **SQLite**: Database
- **Docker**: Containerization

## License

MIT