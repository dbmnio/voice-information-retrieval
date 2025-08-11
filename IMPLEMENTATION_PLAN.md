# Airport Operations Voice AI Assistant - Implementation Plan

## Overview
A simple, focused voice AI assistant for airport operations workers to query flight and equipment information using natural language.

## Tech Stack (Simplicity-First)

### Core Components
1. **Speech-to-Text**: Deepgram STT API (real-time transcription)
2. **Text-to-Speech**: Deepgram TTS API (Aura voices)
3. **LLM**: OpenAI GPT-4o-mini (lightweight, fast, cost-effective)
4. **Database**: SQLite (existing united_airlines_normalized.db)
5. **Framework**: FastAPI (Python) - simple async web server
6. **Frontend**: Single HTML page with Web Audio API

## Architecture (Minimal Components)

```
[Browser Microphone] 
    ↓ (audio stream)
[Web Audio API + VAD]
    ↓ (audio chunks)
[Deepgram STT WebSocket]
    ↓ (text transcript)
[GPT-4o-mini + Function Calling]
    ↓ (SQL query)
[SQLite Database]
    ↓ (results)
[GPT-4o-mini Response Generation]
    ↓ (natural language)
[Deepgram TTS API]
    ↓ (audio)
[Browser Speaker]
```

## Implementation Phases

### Phase 1: Core Infrastructure (4 hours)
1. **Setup FastAPI server**
   - Single `main.py` with all endpoints
   - WebSocket for real-time audio streaming
   - Static file serving for HTML/JS

2. **Database connection layer**
   - Simple SQLite connector class
   - Query execution with parameterization
   - Result formatting utilities

### Phase 2: Voice Processing (4 hours)
1. **Deepgram STT Integration**
   - WebSocket connection management
   - Wake word detection ("Jarvis")
   - Continuous listening with silence detection

2. **Deepgram TTS Integration**
   - REST API for text-to-speech
   - Audio streaming back to browser
   - Voice selection (Aura-asteria for clarity)

### Phase 3: AI Query Agent (6 hours)
1. **Simple Function-Calling Agent**
   ```python
   # Approach: Use GPT-4o-mini with function definitions
   functions = [
       {
           "name": "query_database",
           "description": "Query airport operations database",
           "parameters": {
               "sql": "SQL query to execute",
               "explanation": "What the query finds"
           }
       }
   ]
   ```

2. **Query Generation Strategy**
   - Pass database schema as system prompt
   - Use few-shot examples for common queries
   - Let GPT-4o-mini generate SQL directly
   - Validate SQL before execution

3. **Response Generation**
   - Convert SQL results to natural language
   - Handle "no results" gracefully
   - Add confidence scoring based on query complexity

### Phase 4: Frontend (2 hours)
1. **Single HTML Page**
   ```html
   <!-- index.html -->
   - Microphone permission handling
   - Wake word indicator
   - Transcript display
   - Audio playback
   ```

2. **JavaScript Audio Handler**
   - MediaRecorder API for capture
   - WebSocket for streaming
   - Audio context for playback

## Key Implementation Details

### Wake Word Detection
```python
# Simple approach: Check transcript for "jarvis" or "hey jarvis"
if "jarvis" in transcript.lower():
    start_listening = True
```

### Database Query Examples
```python
# Pre-defined query templates for common questions
QUERY_TEMPLATES = {
    "flight_status": """
        SELECT flight_number, flight_status, 
               scheduled_departure, actual_departure,
               gate_number, aircraft_type
        FROM flights f
        JOIN gates g ON f.gate_id = g.gate_id
        WHERE flight_number = ?
    """,
    
    "equipment_location": """
        SELECT e.entity_id, e.equipment_type, 
               el.location_code, el.equipment_status
        FROM equipment e
        JOIN equipment_locations el ON e.entity_id = el.entity_id
        WHERE e.equipment_type = ? 
        ORDER BY el.timestamp DESC LIMIT 1
    """
}
```

### LLM Prompt Structure
```python
SYSTEM_PROMPT = """
You are an AI assistant for airport operations. You have access to a database with:
- Flights (status, gates, times, crew)
- Equipment (tractors, locations, assignments)
- Employees (shifts, roles, contact info)
- Services (cleaning, catering, status)

[Include full schema here]

Generate SQL queries to answer questions. Be precise and handle edge cases.
If uncertain, respond with "I don't have that information" rather than guessing.
"""
```

### Error Handling & Confidence
```python
def assess_confidence(query_complexity, result_count):
    # Simple heuristic
    if result_count == 0:
        return "low", "I don't have information about that"
    elif "JOIN" in query and result_count > 10:
        return "medium", "Based on available data..."
    else:
        return "high", ""  # No disclaimer needed
```

## Performance Optimizations

1. **Latency Reduction**
   - Keep WebSocket connections alive
   - Pre-warm Deepgram connections
   - Cache common queries
   - Use GPT-4o-mini for speed

2. **Database Performance**
   - Add indexes for common query patterns
   - Pre-compute frequently accessed aggregations
   - Keep connection pool ready

3. **Audio Optimization**
   - Use 16kHz sample rate
   - Implement client-side VAD
   - Stream audio in small chunks

## Testing Strategy

### Test Queries (from PRD)
1. "What is the status of flight UA2406?"
2. "What push back tractor is assigned to flight XYZ?"
3. "Who is the cleaning lead on flight XYZ and what is their phone number?"
4. "When does XYZ's shift end?"
5. "What is the nearest pushback tractor to gate X?"
6. "What ramp team members are on break now?"
7. "What is XYZ's next flight?"

### Success Metrics
- Wake word accuracy: >95%
- Response latency: <3 seconds for 80% of queries
- Answer accuracy: >90%
- Graceful "I don't know" handling

## File Structure (Minimal)
```
/
├── main.py              # FastAPI server + all backend logic
├── index.html           # Single page frontend
├── requirements.txt     # Python dependencies
├── .env                 # API keys
└── united_airlines_normalized (Gauntlet).db
```

## Dependencies
```txt
fastapi==0.104.1
uvicorn==0.24.0
python-dotenv==1.0.0
openai==1.12.0
deepgram-sdk==3.0.0
aiofiles==23.2.1
websockets==12.0
```

## Environment Variables
```env
DEEPGRAM_API_KEY=your_key_here
OPENAI_API_KEY=your_key_here
```

## Estimated Timeline
- Phase 1: 4 hours (infrastructure)
- Phase 2: 4 hours (voice processing)
- Phase 3: 6 hours (AI agent)
- Phase 4: 2 hours (frontend)
- Testing & refinement: 2 hours
**Total: ~18 hours**

## Bonus Features (If Time Permits)
1. **Conversational Memory**
   - Store last 5 interactions
   - Use context for follow-up questions

2. **Clarifying Questions**
   - Detect ambiguous queries
   - Generate clarification prompts

3. **Multi-turn Dialogue**
   - Handle pronouns and references
   - Maintain conversation state

## Risk Mitigation
1. **API Failures**: Implement exponential backoff
2. **SQL Injection**: Use parameterized queries only
3. **No Results**: Always check before speaking
4. **Audio Issues**: Provide visual feedback
5. **Rate Limits**: Implement request queuing
