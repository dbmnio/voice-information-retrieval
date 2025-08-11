#!/usr/bin/env python3
"""
Token server for LiveKit authentication
Generates JWT tokens for clients to connect to LiveKit rooms
"""

import os
import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from livekit import api
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

app = FastAPI(title="Airport Operations Token Server")

# Enable CORS for web clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class TokenRequest(BaseModel):
    """Request model for token generation"""
    identity: Optional[str] = None
    room_name: Optional[str] = "airport-ops"
    metadata: Optional[dict] = None

@app.get("/")
async def serve_index():
    """Serve the main web interface"""
    return FileResponse("index.html")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "livekit_url": LIVEKIT_URL,
        "service": "Airport Operations Voice Assistant"
    }

@app.post("/api/token")
async def create_token(request: TokenRequest):
    """Generate a LiveKit access token for room connection"""
    try:
        # Generate unique identity if not provided
        if not request.identity:
            request.identity = f"user-{datetime.now().timestamp()}"
        
        # Create access token
        token = api.AccessToken(
            api_key=LIVEKIT_API_KEY,
            api_secret=LIVEKIT_API_SECRET
        )
        
        # Configure the token with identity and grant
        token = token.with_identity(request.identity)\
            .with_name(request.identity)\
            .with_ttl(timedelta(hours=6))\
            .with_grants(api.VideoGrants(
                room_join=True,
                room=request.room_name,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=True,
                can_update_own_metadata=True
            ))
        
        # Configure room to request an agent when this participant joins
        # This is the key to triggering agent dispatch in LiveKit
        from livekit.api import RoomConfiguration, RoomAgentDispatch
        
        room_config = RoomConfiguration(
            agents=[
                RoomAgentDispatch(
                    agent_name="",  # Empty means any available agent
                    metadata="{}"   # Optional metadata for the agent
                )
            ]
        )
        
        token = token.with_room_config(room_config)
        
        # Add metadata if provided
        if request.metadata:
            token = token.with_metadata(str(request.metadata))
        
        # Generate JWT
        jwt_token = token.to_jwt()
        
        logger.info(f"Token created for {request.identity} in room {request.room_name}")
        
        return {
            "token": jwt_token,
            "url": LIVEKIT_URL,
            "room": request.room_name,
            "identity": request.identity
        }
        
    except Exception as e:
        logger.error(f"Token generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/connection-details")
async def get_connection_details():
    """Get LiveKit connection details for client configuration"""
    return {
        "url": LIVEKIT_URL,
        "default_room": "airport-ops",
        "ice_servers": [
            {
                "urls": ["stun:stun.l.google.com:19302"]
            }
        ]
    }

@app.post("/api/room/create")
async def create_room(room_name: str = "airport-ops"):
    """Create a new LiveKit room (optional - rooms are created automatically)"""
    try:
        # In production, you might want to pre-create rooms with specific settings
        # For now, LiveKit creates rooms automatically when participants join
        return {
            "room": room_name,
            "status": "ready",
            "message": "Room will be created when first participant joins"
        }
    except Exception as e:
        logger.error(f"Room creation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    logger.info(f"Starting token server on http://localhost:8080")
    logger.info(f"LiveKit URL: {LIVEKIT_URL}")
    uvicorn.run(app, host="0.0.0.0", port=8080)