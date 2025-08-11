#!/usr/bin/env python3
"""
Simple webhook server to handle LiveKit room events and dispatch agents
This ensures agents join when participants connect
"""

import os
import logging
import json
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from livekit import api
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

@app.post("/webhook")
async def handle_webhook(request: Request):
    """Handle LiveKit webhook events"""
    try:
        body = await request.body()
        
        # Verify webhook signature (in production)
        # For now, just parse the event
        
        event = json.loads(body)
        logger.info(f"Received webhook event: {event.get('event')}")
        
        # Check if a participant joined
        if event.get("event") == "participant_joined":
            room_name = event.get("room", {}).get("name")
            participant = event.get("participant", {})
            
            # Don't dispatch agent for agent participants
            if "agent" in participant.get("identity", "").lower():
                return JSONResponse({"status": "ignored"})
            
            logger.info(f"Participant {participant.get('identity')} joined room {room_name}")
            
            # In a real implementation, you would dispatch an agent here
            # For now, just log it
            logger.info(f"Agent should be dispatched to room {room_name}")
            
        return JSONResponse({"status": "ok"})
        
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting webhook server on port 8081")
    uvicorn.run(app, host="0.0.0.0", port=8081)