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
                if "sully" in transcript.lower() or "hey sully" in transcript.lower():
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

class AIQueryAgent:
    def __init__(self, api_key: str, db_manager: DatabaseManager):
        self.client = AsyncOpenAI(api_key=api_key)
        self.db = db_manager
        self.schema = None
        logger.info("AIQueryAgent initialized")
    
    async def initialize_schema(self):
        """Load database schema for context"""
        self.schema = await self.db.get_schema()
        logger.info("Schema loaded for AI agent")
    
    def get_system_prompt(self) -> str:
        """Generate system prompt with database schema"""
        return f"""You are an AI assistant for airport operations staff. You help answer questions about flights, equipment, employees, and services.

You have access to a SQLite database with the following schema:

{self.schema}

When asked a question, generate a SQL query to retrieve the relevant information. Follow these rules:
1. Only use tables and columns that exist in the schema above
2. Use proper JOIN conditions when querying multiple tables
3. Always use parameterized queries with ? placeholders for user inputs
4. Return specific, relevant columns rather than SELECT *
5. Limit results appropriately (usually 10-20 rows max)
6. Handle flight numbers with or without the 'UA' prefix
7. Be aware that times are stored as timestamps

Common query patterns:
- Flight status: Check flights table for flight_status, gates, times
- Equipment location: Join equipment and equipment_locations tables
- Employee information: Join employees, employee_roles, and employee_shifts
- Service assignments: Check flight_services and flight_service_assignments

If you cannot answer with confidence, respond with "UNCERTAIN" followed by an explanation."""
    
    def extract_sql_from_response(self, response: str) -> Optional[str]:
        """Extract SQL query from LLM response"""
        # Look for SQL between backticks or after SELECT
        import re
        
        # Try to find SQL in code blocks
        sql_match = re.search(r'```sql\n(.*?)\n```', response, re.DOTALL | re.IGNORECASE)
        if sql_match:
            return sql_match.group(1).strip()
        
        # Try to find SQL in single backticks
        sql_match = re.search(r'`(SELECT.*?)`', response, re.DOTALL | re.IGNORECASE)
        if sql_match:
            return sql_match.group(1).strip()
        
        # Look for SELECT statement directly
        if 'SELECT' in response.upper():
            lines = response.split('\n')
            sql_lines = []
            in_query = False
            for line in lines:
                if 'SELECT' in line.upper():
                    in_query = True
                if in_query:
                    sql_lines.append(line)
                    if ';' in line:
                        break
            if sql_lines:
                return ' '.join(sql_lines).strip()
        
        return None
    
    async def process_query(self, user_query: str) -> Dict[str, Any]:
        """Process natural language query and return results"""
        logger.info(f"Processing query: {user_query}")
        
        try:
            # Initialize schema if not loaded
            if not self.schema:
                await self.initialize_schema()
            
            # Generate SQL using GPT-4o-mini with function calling
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": self.get_system_prompt()},
                    {"role": "user", "content": f"Generate a SQL query to answer: {user_query}"}
                ],
                temperature=0.1,
                max_tokens=500,
                functions=[{
                    "name": "execute_sql",
                    "description": "Execute a SQL query on the airport operations database",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "The SQL query to execute"
                            },
                            "explanation": {
                                "type": "string",
                                "description": "Brief explanation of what the query retrieves"
                            }
                        },
                        "required": ["query", "explanation"]
                    }
                }],
                function_call="auto"
            )
            
            # Check if function was called
            message = response.choices[0].message
            
            if message.function_call:
                function_args = json.loads(message.function_call.arguments)
                sql_query = function_args.get("query", "")
                explanation = function_args.get("explanation", "")
                
                logger.info(f"Generated SQL: {sql_query}")
                logger.info(f"Explanation: {explanation}")
                
                # Validate SQL (basic check)
                if not sql_query or "DROP" in sql_query.upper() or "DELETE" in sql_query.upper() or "UPDATE" in sql_query.upper() or "INSERT" in sql_query.upper():
                    return {
                        "success": False,
                        "error": "Invalid or potentially harmful SQL query",
                        "confidence": "low"
                    }
                
                # Execute query
                try:
                    results = await self.db.execute_query(sql_query)
                    
                    # Assess confidence
                    confidence = "high"
                    disclaimer = ""
                    
                    if len(results) == 0:
                        confidence = "low"
                        disclaimer = "No results found for your query."
                    elif len(results) > 20:
                        confidence = "medium"
                        disclaimer = "Showing partial results."
                        results = results[:20]
                    
                    return {
                        "success": True,
                        "results": results,
                        "count": len(results),
                        "sql": sql_query,
                        "explanation": explanation,
                        "confidence": confidence,
                        "disclaimer": disclaimer
                    }
                    
                except Exception as e:
                    logger.error(f"SQL execution error: {e}")
                    return {
                        "success": False,
                        "error": f"Database error: {str(e)}",
                        "confidence": "low"
                    }
            
            # If no function call, check for uncertainty
            if "UNCERTAIN" in message.content:
                return {
                    "success": False,
                    "error": "I don't have enough information to answer that question accurately.",
                    "confidence": "low"
                }
            
            # Try to extract SQL from regular response
            sql_query = self.extract_sql_from_response(message.content)
            if sql_query:
                results = await self.db.execute_query(sql_query)
                return {
                    "success": True,
                    "results": results,
                    "count": len(results),
                    "sql": sql_query,
                    "confidence": "medium"
                }
            
            return {
                "success": False,
                "error": "Could not generate a valid SQL query",
                "confidence": "low"
            }
            
        except Exception as e:
            logger.error(f"Query processing error: {e}")
            return {
                "success": False,
                "error": str(e),
                "confidence": "low"
            }
    
    async def format_response(self, query_result: Dict[str, Any], original_query: str) -> str:
        """Convert query results to natural language response"""
        if not query_result["success"]:
            return query_result.get("error", "I couldn't process that query.")
        
        results = query_result["results"]
        count = query_result["count"]
        explanation = query_result.get("explanation", "")
        
        if count == 0:
            return "I don't have any information about that in the database."
        
        # Use GPT to format the response naturally
        try:
            # Prepare results summary
            results_text = json.dumps(results[:5], indent=2) if results else "No results"
            
            response = await self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a helpful airport operations assistant. Convert database query results into clear, concise natural language responses. Be specific and include relevant details like times, gates, and status."},
                    {"role": "user", "content": f"""
Original question: {original_query}
Query explanation: {explanation}
Results (showing first {min(5, count)} of {count}):
{results_text}

Provide a natural language response that answers the question based on these results. Be concise but complete."""}
                ],
                temperature=0.3,
                max_tokens=200
            )
            
            natural_response = response.choices[0].message.content
            
            # Add disclaimer if needed
            if query_result.get("disclaimer"):
                natural_response += f" {query_result['disclaimer']}"
            
            return natural_response
            
        except Exception as e:
            logger.error(f"Response formatting error: {e}")
            # Fallback to basic formatting
            if count == 1:
                return f"{explanation} {json.dumps(results[0], indent=2)}"
            else:
                return f"{explanation} Found {count} results. First result: {json.dumps(results[0], indent=2)}"

class TTSRequest(BaseModel):
    text: str
    voice: Optional[str] = "alloy"

class STTRequest(BaseModel):
    audio: str  # Base64 encoded audio

class QueryRequest(BaseModel):
    query: str

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up FastAPI application")
    app.state.db = DatabaseManager(DATABASE_PATH)
    app.state.stt = OpenAISTTManager(OPENAI_API_KEY)
    app.state.tts = OpenAITTSManager(OPENAI_API_KEY)
    app.state.agent = AIQueryAgent(OPENAI_API_KEY, app.state.db)
    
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

@app.get("/debug")
async def serve_debug():
    return FileResponse("debug.html")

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

@app.post("/api/nl-query")
async def natural_language_query(request: QueryRequest):
    """Process natural language query and return results with audio"""
    try:
        # Process query with AI agent
        query_result = await app.state.agent.process_query(request.query)
        
        # Format response as natural language
        natural_response = await app.state.agent.format_response(query_result, request.query)
        
        # Generate TTS audio for the response
        audio_data = await app.state.tts.synthesize(natural_response)
        
        return {
            "text_response": natural_response,
            "audio": audio_data.hex() if audio_data else None,
            "query_result": query_result,
            "confidence": query_result.get("confidence", "low")
        }
        
    except Exception as e:
        logger.error(f"Natural language query error: {e}")
        error_message = "I'm sorry, I encountered an error processing your query."
        audio_data = await app.state.tts.synthesize(error_message)
        return {
            "text_response": error_message,
            "audio": audio_data.hex() if audio_data else None,
            "query_result": {"success": False, "error": str(e)},
            "confidence": "low"
        }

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
                        
                        # Process the query automatically
                        await websocket.send_json({
                            "type": "processing",
                            "message": "Processing your query..."
                        })
                        
                        # Use the AI agent to process the query
                        query_result = await app.state.agent.process_query(transcript)
                        natural_response = await app.state.agent.format_response(query_result, transcript)
                        
                        # Generate audio response
                        audio_data = await app.state.tts.synthesize(natural_response)
                        
                        # Send response back
                        await websocket.send_json({
                            "type": "response",
                            "text": natural_response,
                            "audio": audio_data.hex() if audio_data else None,
                            "confidence": query_result.get("confidence", "low")
                        })
                        
                        # Reset for next query
                        stt_manager.wake_word_detected = False
                    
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
