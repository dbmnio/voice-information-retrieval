#!/bin/bash

# Airport Operations Voice Assistant - Startup Script

echo "🛩️ Starting Sully - Airport Operations Voice Assistant"
echo "================================================"

# Check for .env file
if [ ! -f .env ]; then
    echo "⚠️  Warning: .env file not found!"
    echo "Creating .env from .env.example..."
    cp .env.example .env
    echo "Please edit .env and add your OPENAI_API_KEY"
    exit 1
fi

# Check if OPENAI_API_KEY is set
if ! grep -q "OPENAI_API_KEY=sk-" .env; then
    echo "❌ Error: OPENAI_API_KEY not set in .env file"
    echo "Please edit .env and add your OpenAI API key"
    exit 1
fi

# Check Docker
if ! command -v docker &> /dev/null; then
    echo "❌ Error: Docker is not installed"
    echo "Please install Docker from https://docker.com"
    exit 1
fi

# Check Docker Compose
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Error: Docker Compose is not installed"
    echo "Please install Docker Compose"
    exit 1
fi

echo "✅ Prerequisites checked"
echo ""

# Start services
echo "🚀 Starting services..."
docker-compose up -d

# Wait for services to be ready
echo "⏳ Waiting for services to be ready..."
sleep 5

# Check service health
echo ""
echo "🔍 Checking service status..."
docker-compose ps

echo ""
echo "✅ Services started successfully!"
echo ""
echo "📱 Access the application:"
echo "   Web Interface: http://localhost:8080"
echo "   LiveKit Server: ws://localhost:7880"
echo ""
echo "📝 View logs:"
echo "   All services: docker-compose logs -f"
echo "   Agent only: docker-compose logs -f agent"
echo "   Token server: docker-compose logs -f web"
echo ""
echo "🛑 To stop all services:"
echo "   docker-compose down"
echo ""
echo "Ready! Open http://localhost:8080 in your browser and click 'Connect' to start."