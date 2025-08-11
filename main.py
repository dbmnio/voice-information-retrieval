import os
import json
import sqlite3
import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import aiosqlite
from dotenv import load_dotenv
import websockets
from deepgram import DeepgramClient, LiveTranscriptionEvents, LiveOptions
import httpx

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DATABASE_PATH = "united_airlines_normalized (Gauntlet).db"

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

class DeepgramSTTManager:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = DeepgramClient(api_key)
        self.connection = None
        self.transcript_buffer = []
        self.is_listening = False
        self.wake_word_detected = False
        logger.info("DeepgramSTTManager initialized")
    
    async def connect(self, websocket: WebSocket):
        logger.info("Connecting to Deepgram STT")
        try:
            self.connection = self.client.listen.asynclive.v("1")
            
            options = LiveOptions(
                model="nova-2",
                language="en-US",
                smart_format=True,
                encoding="linear16",
                sample_rate=16000,
                channels=1,
                interim_results=True,
                utterance_end_ms=1000,
                vad_events=True,
                endpointing=300
            )
            
            def on_message(self, result, **kwargs):
                transcript = result.channel.alternatives[0].transcript
                if transcript:
                    logger.info(f"STT Transcript: {transcript}")
                    self.transcript_buffer.append(transcript)
                    
                    if not self.wake_word_detected:
                        if "jarvis" in transcript.lower() or "hey jarvis" in transcript.lower():
                            self.wake_word_detected = True
                            self.is_listening = True
                            logger.info("✅ Wake word detected! Now listening...")
                            asyncio.create_task(websocket.send_json({
                                "type": "wake_word_detected",
                                "message": "Jarvis is listening..."
                            }))
                    elif self.is_listening:
                        asyncio.create_task(websocket.send_json({
                            "type": "transcript",
                            "text": transcript,
                            "is_final": result.is_final
                        }))
            
            def on_error(self, error, **kwargs):
                logger.error(f"Deepgram STT error: {error}")
            
            def on_utterance_end(self, utterance_end, **kwargs):
                if self.is_listening and self.transcript_buffer:
                    full_transcript = " ".join(self.transcript_buffer)
                    logger.info(f"Utterance complete: {full_transcript}")
                    self.transcript_buffer = []
                    asyncio.create_task(websocket.send_json({
                        "type": "utterance_complete",
                        "text": full_transcript
                    }))
            
            self.connection.on(LiveTranscriptionEvents.Transcript, on_message)
            self.connection.on(LiveTranscriptionEvents.Error, on_error)
            self.connection.on(LiveTranscriptionEvents.UtteranceEnd, on_utterance_end)
            
            await self.connection.start(options)
            logger.info("Deepgram STT connection established")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to Deepgram: {e}")
            return False
    
    async def send_audio(self, audio_data: bytes):
        if self.connection:
            try:
                await self.connection.send(audio_data)
                logger.debug(f"Sent {len(audio_data)} bytes to Deepgram")
            except Exception as e:
                logger.error(f"Error sending audio to Deepgram: {e}")
    
    async def disconnect(self):
        if self.connection:
            try:
                await self.connection.finish()
                logger.info("Deepgram STT connection closed")
            except Exception as e:
                logger.error(f"Error disconnecting from Deepgram: {e}")

class DeepgramTTSManager:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.voice = "aura-asteria-en"
        logger.info("DeepgramTTSManager initialized")
    
    async def synthesize(self, text: str) -> Optional[bytes]:
        logger.info(f"Synthesizing speech for: {text[:50]}...")
        
        url = "https://api.deepgram.com/v1/speak"
        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "application/json"
        }
        
        params = {
            "model": self.voice,
            "encoding": "linear16",
            "sample_rate": 16000
        }
        
        data = {"text": text}
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    url,
                    headers=headers,
                    params=params,
                    json=data,
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    audio_data = response.content
                    logger.info(f"TTS successful: {len(audio_data)} bytes generated")
                    return audio_data
                else:
                    logger.error(f"TTS error: {response.status_code} - {response.text}")
                    return None
                    
        except Exception as e:
            logger.error(f"TTS synthesis error: {e}")
            return None

class TTSRequest(BaseModel):
    text: str

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up FastAPI application")
    app.state.db = DatabaseManager(DATABASE_PATH)
    app.state.stt = DeepgramSTTManager(DEEPGRAM_API_KEY)
    app.state.tts = DeepgramTTSManager(DEEPGRAM_API_KEY)
    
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
            "stt": "Deepgram",
            "tts": "Deepgram"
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
        audio_data = await app.state.tts.synthesize(request.text)
        if audio_data:
            return JSONResponse(
                content={
                    "audio": audio_data.hex(),
                    "format": "linear16",
                    "sample_rate": 16000
                }
            )
        else:
            raise HTTPException(status_code=500, detail="TTS synthesis failed")
    except Exception as e:
        logger.error(f"TTS endpoint error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.websocket("/ws/audio")
async def websocket_audio_endpoint(websocket: WebSocket):
    await websocket.accept()
    logger.info("WebSocket connection accepted")
    
    stt_manager = DeepgramSTTManager(DEEPGRAM_API_KEY)
    
    try:
        connected = await stt_manager.connect(websocket)
        if not connected:
            await websocket.send_json({
                "type": "error",
                "message": "Failed to connect to Deepgram STT"
            })
            return
        
        await websocket.send_json({
            "type": "status",
            "message": "Connected to voice processing"
        })
        
        while True:
            data = await websocket.receive()
            
            if "bytes" in data:
                audio_bytes = data["bytes"]
                logger.debug(f"Received {len(audio_bytes)} audio bytes from client")
                await stt_manager.send_audio(audio_bytes)
                
            elif "text" in data:
                message = json.loads(data["text"])
                
                if message.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
                    
                elif message.get("type") == "reset":
                    stt_manager.wake_word_detected = False
                    stt_manager.is_listening = False
                    stt_manager.transcript_buffer = []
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
        await stt_manager.disconnect()
        logger.info("WebSocket connection closed")

if __name__ == "__main__":
    import uvicorn
    logger.info("Starting server on http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")