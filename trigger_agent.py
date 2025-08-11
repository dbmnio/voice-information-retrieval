#!/usr/bin/env python3
"""
Manually trigger an agent job for a room
Run this after connecting to the room from the browser
"""

import os
import sys
import asyncio
from livekit import api
from dotenv import load_dotenv

load_dotenv()

LIVEKIT_URL = os.getenv("LIVEKIT_URL", "http://localhost:7880")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

async def trigger_agent_job(room_name: str = "airport-ops"):
    """Manually create an agent job for a room"""
    
    # Create API client
    lk_api = api.LiveKitAPI(
        url=LIVEKIT_URL,
        api_key=LIVEKIT_API_KEY,
        api_secret=LIVEKIT_API_SECRET
    )
    
    try:
        # List rooms to verify our room exists
        rooms = await lk_api.room.list_rooms()
        print(f"Active rooms: {[r.name for r in rooms]}")
        
        # Find our room
        target_room = None
        for room in rooms:
            if room.name == room_name:
                target_room = room
                break
        
        if not target_room:
            print(f"Room '{room_name}' not found. Make sure a participant has joined first.")
            return
        
        print(f"Found room: {target_room.name} with {target_room.num_participants} participants")
        
        # List available workers
        workers = await lk_api.agent.list_workers()
        print(f"Available agent workers: {workers}")
        
        if not workers.agents:
            print("No agent workers available!")
            return
        
        # Create a job assignment (this is internal API, might not be directly available)
        # In production, this would be handled by dispatch rules
        print(f"\nAgent should be dispatched automatically if configured correctly.")
        print("If agent is not joining, check:")
        print("1. Agent worker is running and registered")
        print("2. Agent's request_fnc returns True for this room")
        print("3. No errors in agent logs")
        
    except Exception as e:
        print(f"Error: {e}")
    
    finally:
        await lk_api.aclose()

if __name__ == "__main__":
    room = sys.argv[1] if len(sys.argv) > 1 else "airport-ops"
    asyncio.run(trigger_agent_job(room))