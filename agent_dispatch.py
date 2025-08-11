#!/usr/bin/env python3
"""
Simple script to create agent dispatch rules for LiveKit
This ensures agents automatically join rooms when participants connect
"""

import os
import asyncio
from livekit import api
from dotenv import load_dotenv

load_dotenv()

LIVEKIT_URL = os.getenv("LIVEKIT_URL", "http://localhost:7880")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

async def create_dispatch_rule():
    """Create a dispatch rule for the airport-ops room"""
    
    # Create API client
    lk_api = api.LiveKitAPI(
        url=LIVEKIT_URL,
        api_key=LIVEKIT_API_KEY,
        api_secret=LIVEKIT_API_SECRET
    )
    
    try:
        # Create dispatch rule for airport-ops rooms
        dispatch_rule = api.CreateAgentDispatchRuleRequest(
            room="airport-ops",  # Room name pattern
            metadata={"type": "airport_assistant"},
            agent_name="",  # Empty means any available agent
        )
        
        response = await lk_api.agent.create_dispatch_rule(dispatch_rule)
        print(f"Created dispatch rule: {response}")
        
    except Exception as e:
        print(f"Error creating dispatch rule: {e}")
        # This might fail if the API doesn't support it, which is OK
        # The agent should still work with request_fnc
    
    finally:
        await lk_api.aclose()

if __name__ == "__main__":
    asyncio.run(create_dispatch_rule())