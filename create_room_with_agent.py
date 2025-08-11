#!/usr/bin/env python3
"""
Create a LiveKit room with agent requirements
This ensures an agent is dispatched when participants join
"""

import os
import asyncio
from livekit import api
from livekit.api import CreateRoomRequest
from dotenv import load_dotenv

load_dotenv()

LIVEKIT_URL = os.getenv("LIVEKIT_URL", "http://localhost:7880")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

async def create_room_with_agent():
    """Create a room that requires an agent"""
    
    # Create API client
    lk_api = api.LiveKitAPI(
        url=LIVEKIT_URL,
        api_key=LIVEKIT_API_KEY,
        api_secret=LIVEKIT_API_SECRET
    )
    
    try:
        # Create room with agent metadata
        room_request = CreateRoomRequest(
            name="airport-ops",
            empty_timeout=20,  # Room closes after 20 seconds of being empty
            max_participants=10,
            metadata="{\"require_agent\": true}"  # This signals that an agent should join
        )
        
        room = await lk_api.room.create_room(room_request)
        print(f"Created room: {room.name}")
        print(f"Room SID: {room.sid}")
        print(f"Metadata: {room.metadata}")
        
        # List agents to verify they're available
        agents = await lk_api.agent.list_workers()
        print(f"\nAvailable agents: {agents}")
        
    except Exception as e:
        print(f"Error: {e}")
        # Room might already exist, which is fine
    
    finally:
        await lk_api.aclose()

if __name__ == "__main__":
    asyncio.run(create_room_with_agent())