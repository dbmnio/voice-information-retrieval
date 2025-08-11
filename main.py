import os
import json
import sqlite3
import asyncio
import logging
import base64
import io
from typing import Dict, List, Any, Optional
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, UploadFile, File
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import aiosqlite
from dotenv import load_dotenv
from openai import AsyncOpenAI
import httpx

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DATABASE_PATH = "united_airlines_normalized.db"

class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        logger.info(f"Initializing DatabaseManager with path: {db_path}")
    
    async def execute_query(self, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        logger.info(f"Executing query: {query[:100]}... with params: {params}")
        try:
            async with aiosqlite.connect(self.db_path) as db:
                db.row_factory = aiosqlite.Row
                async with db.execute(query, params) as cursor:
                    rows = await cursor.fetchall()
                    results = [dict(row) for row in rows]
                    logger.info(f"Query returned {len(results)} rows")
                    return results
        except Exception as e:
            logger.error(f"Database query error: {e}")
            raise
    
    async def get_schema(self) -> str:
        logger.info("Fetching database schema")
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT sql FROM sqlite_master WHERE type='table'") as cursor:
                rows = await cursor.fetchall()
                schema = "\n".join([row[0] for row in rows if row[0]])
                logger.info(f"Schema fetched: {len(schema)} characters")
                return schema

class OpenAISTTManager:
    def __init__(self, api_key: str):
        self.client = AsyncOpenAI(api_key=api_key)
        self.audio_buffer = bytearray()
        self.is_recording = False
        self.wake_word_detected = False
        self.last_transcript = ""
        logger.info("OpenAISTTManager initialized")
    
    async def transcribe_audio(self, audio_data: bytes) -> Optional[str]:
        """Transcribe audio using OpenAI Whisper API"""
        try:
            # Create a file-like object from bytes
            audio_file = io.BytesIO(audio_data)
            audio_file.name = "audio.webm"  # Name needed for API
            
            logger.info(f"Sending {len(audio_data)} bytes to Whisper API")
            
            response = await self.client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language="en",
                response_format="text"
            )
            
            transcript = response.strip()
            logger.info(f"Whisper transcript: {transcript}")
            
            # Check for wake word
            if not self.wake_word_detected:
                if "jarvis" in transcript.lower() or "hey jarvis" in transcript.lower():
                    self.wake_word_detected = True
                    logger.info("✅ Wake word detected!")
                    return "wake_word_detected"
            
            return transcript if transcript else None
            
        except Exception as e:
            logger.error(f"Whisper transcription error: {e}")
            return None
    
    def reset(self):
        """Reset the STT manager state"""
        self.audio_buffer = bytearray()
        self.wake_word_detected = False
        self.is_recording = False
        logger.info("STT manager reset")

class OpenAITTSManager:
    def __init__(self, api_key: str):
        self.client = AsyncOpenAI(api_key=api_key)
        self.voice = "alloy"  # Options: alloy, echo, fable, onyx, nova, shimmer
        logger.info("OpenAITTSManager initialized")
    
    async def synthesize(self, text: str) -> Optional[bytes]:
        """Synthesize speech using OpenAI TTS API"""
        logger.info(f"Synthesizing speech for: {text[:50]}...")
        
        try:
            response = await self.client.audio.speech.create(
                model="tts-1",  # or "tts-1-hd" for higher quality
                voice=self.voice,
                input=text,
                response_format="mp3"
            )
            
            # Get audio data as bytes
            audio_data = response.read()
            logger.info(f"TTS successful: {len(audio_data)} bytes generated")
            return audio_data
            
        except Exception as e:
            logger.error(f"TTS synthesis error: {e}")
            return None

class TTSRequest(BaseModel):
    text: str
    voice: Optional[str] = "alloy"

class STTRequest(BaseModel):
    audio: str  # Base64 encoded audio

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up FastAPI application")
    app.state.db = DatabaseManager(DATABASE_PATH)
    app.state.stt = OpenAISTTManager(OPENAI_API_KEY)
    app.state.tts = OpenAITTSManager(OPENAI_API_KEY)
    
    try:
        async with aiosqlite.connect(DATABASE_PATH) as db:
            async with db.execute("SELECT COUNT(*) FROM flights") as cursor:
                count = await cursor.fetchone()
                logger.info(f"✅ Database connected: {count[0]} flights found")
    except Exception as e:
        logger.error(f"Database connection test failed: {e}")
    
    yield
    
    logger.info("Shutting down FastAPI application")

app = FastAPI(lifespan=lifespan)

@app.get("/")
async def serve_index():
    return FileResponse("index.html")

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "database": DATABASE_PATH,
            "stt": "OpenAI Whisper",
            "tts": "OpenAI TTS"
        }
    }

@app.get("/api/schema")
async def get_schema():
    try:
        schema = await app.state.db.get_schema()
        return {"schema": schema}
    except Exception as e:
        logger.error(f"Schema fetch error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/query")
async def execute_query(query: str, params: List[Any] = []):
    try:
        results = await app.state.db.execute_query(query, tuple(params))
        return {"results": results, "count": len(results)}
    except Exception as e:
        logger.error(f"Query execution error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/tts")
async def text_to_speech(request: TTSRequest):
    try:
        # Update voice if specified
        if request.voice:
            app.state.tts.voice = request.voice
            
        audio_data = await app.state.tts.synthesize(request.text)
        if audio_data:
            # Return as MP3 audio response
            return Response(
                content=audio_data,
                media_type="audio/mpeg",
                headers={
                    "Content-Disposition": "inline; filename=speech.mp3"
                }
            )
        else:
            raise HTTPException(status_code=500, detail="TTS synthesis failed")
    except Exception as e:
        logger.error(f"TTS endpoint error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/stt")
async def speech_to_text(request: STTRequest):
    try:
        # Decode base64 audio
        audio_data = base64.b64decode(request.audio)
        logger.info(f"Received {len(audio_data)} bytes for transcription")
        
        # Transcribe using Whisper
        transcript = await app.state.stt.transcribe_audio(audio_data)
        
        if transcript == "wake_word_detected":
            return {
                "transcript": "",
                "wake_word_detected": True,
                "message": "Jarvis is listening..."
            }
        elif transcript:
            return {
                "transcript": transcript,
                "wake_word_detected": app.state.stt.wake_word_detected
            }
        else:
            return {
                "transcript": "",
                "wake_word_detected": False,
                "error": "No speech detected"
            }
            
    except Exception as e:
        logger.error(f"STT endpoint error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/reset")
async def reset_system():
    """Reset the STT system state"""
    app.state.stt.reset()
    return {"status": "reset", "message": "System reset successfully"}

@app.websocket("/ws/audio")
async def websocket_audio_endpoint(websocket: WebSocket):
    await websocket.accept()
    logger.info("WebSocket connection accepted")
    
    stt_manager = app.state.stt
    audio_chunks = []
    silence_counter = 0
    
    try:
        await websocket.send_json({
            "type": "status",
            "message": "Connected to voice processing"
        })
        
        while True:
            data = await websocket.receive()
            
            if "bytes" in data:
                audio_bytes = data["bytes"]
                audio_chunks.append(audio_bytes)
                logger.debug(f"Received audio chunk: {len(audio_bytes)} bytes")
                
                # Check for silence or enough audio accumulated (every ~1 second of audio)
                if len(audio_chunks) >= 20:  # Approximately 1 second at 50ms chunks
                    # Combine chunks
                    combined_audio = b''.join(audio_chunks)
                    audio_chunks = []
                    
                    # Process with Whisper
                    transcript = await stt_manager.transcribe_audio(combined_audio)
                    
                    if transcript == "wake_word_detected":
                        await websocket.send_json({
                            "type": "wake_word_detected",
                            "message": "Jarvis is listening..."
                        })
                    elif transcript and stt_manager.wake_word_detected:
                        await websocket.send_json({
                            "type": "transcript",
                            "text": transcript,
                            "is_final": True
                        })
                    
            elif "text" in data:
                message = json.loads(data["text"])
                
                if message.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
                    
                elif message.get("type") == "audio_data":
                    # Handle base64 encoded audio
                    audio_b64 = message.get("audio")
                    if audio_b64:
                        audio_bytes = base64.b64decode(audio_b64)
                        transcript = await stt_manager.transcribe_audio(audio_bytes)
                        
                        if transcript == "wake_word_detected":
                            await websocket.send_json({
                                "type": "wake_word_detected",
                                "message": "Jarvis is listening..."
                            })
                        elif transcript:
                            await websocket.send_json({
                                "type": "transcript",
                                "text": transcript,
                                "is_final": True
                            })
                    
                elif message.get("type") == "reset":
                    stt_manager.reset()
                    audio_chunks = []
                    logger.info("STT state reset")
                    await websocket.send_json({
                        "type": "status",
                        "message": "Waiting for wake word..."
                    })
                    
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected by client")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await websocket.send_json({
            "type": "error",
            "message": str(e)
        })
    finally:
        logger.info("WebSocket connection closed")

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting server on http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
