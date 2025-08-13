#!/usr/bin/env python3
"""
Airport Operations Voice AI Agent using LiveKit v1.0
Provides real-time voice assistance for airport staff with database queries
"""

import os
import logging
from typing import Optional
from datetime import datetime

from livekit import agents
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    RunContext,
    WorkerOptions,
    cli,
    function_tool,
    AutoSubscribe
)
from livekit.plugins import openai, silero
import aiosqlite
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database path
DB_PATH = "united_airlines_normalized.db"

# Function tools for database queries
@function_tool
async def query_flight_status(
    context: RunContext,
    flight_number: str
) -> str:
    """Get the current status and details of a specific flight"""
    try:
        # Handle flight number with or without UA prefix
        flight_variants = [flight_number, f"UA{flight_number}"]
        
        query = """
            SELECT 
                f.flight_number,
                f.flight_status,
                f.scheduled_departure,
                f.actual_departure,
                f.scheduled_arrival,
                f.actual_arrival,
                g.gate_number,
                f.aircraft_type,
                f.origin_airport_code,
                f.destination_airport_code,
                f.passenger_count
            FROM flights f
            LEFT JOIN gates g ON f.gate_id = g.gate_id
            WHERE f.flight_number IN (?, ?)
            ORDER BY f.scheduled_departure DESC
            LIMIT 1
        """
        
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(query, flight_variants)
            result = await cursor.fetchone()
            
            if result:
                return _format_flight_info(result)
            else:
                return f"I couldn't find information for flight {flight_number}"
                
    except Exception as e:
        logger.error(f"Error querying flight status: {e}")
        return f"I encountered an error looking up flight {flight_number}"

@function_tool
async def find_equipment(
    context: RunContext,
    flight_or_location: str
) -> str:
    """Find equipment (tractors, etc.) for a flight or location"""
    try:
        # First check if it's a flight
        query_flight = """
            SELECT 
                e.entity_id,
                e.equipment_type,
                e.equipment_model,
                el.location_code,
                el.equipment_status
            FROM equipment_locations el
            JOIN equipment e ON el.entity_id = e.entity_id
            JOIN flights f ON el.flight_id = f.flight_id
            WHERE f.flight_number IN (?, ?)
            ORDER BY el.timestamp DESC
            LIMIT 5
        """
        
        # Also check by location/gate
        query_location = """
            SELECT 
                e.entity_id,
                e.equipment_type,
                e.equipment_model,
                e.assigned_zone,
                e.primary_gates
            FROM equipment e
            WHERE e.assigned_zone LIKE ? OR e.primary_gates LIKE ?
            LIMIT 5
        """
        
        async with aiosqlite.connect(DB_PATH) as db:
            # Try as flight first
            flight_variants = [flight_or_location, f"UA{flight_or_location}"]
            cursor = await db.execute(query_flight, flight_variants)
            results = await cursor.fetchall()
            
            if results:
                equipment_list = []
                for row in results:
                    equipment_list.append(f"- {row[1]} ({row[0]}): {row[2]}, Status: {row[4]}, Location: {row[3]}")
                return f"Equipment for {flight_or_location}:\n" + "\n".join(equipment_list)
            
            # Try as location
            location_pattern = f"%{flight_or_location}%"
            cursor = await db.execute(query_location, (location_pattern, location_pattern))
            results = await cursor.fetchall()
            
            if results:
                equipment_list = []
                for row in results:
                    equipment_list.append(f"- {row[1]} ({row[0]}): {row[2]}, Zone: {row[3]}, Gates: {row[4]}")
                return f"Equipment at/near {flight_or_location}:\n" + "\n".join(equipment_list)
            
            return f"No equipment found for {flight_or_location}"
            
    except Exception as e:
        logger.error(f"Error finding equipment: {e}")
        return "I encountered an error searching for equipment"

@function_tool
async def check_staff(
    context: RunContext,
    query_type: str,
    identifier: Optional[str] = None
) -> str:
    """Check staff information - shifts, roles, or assignments"""
    try:
        if "shift" in query_type.lower() or "on duty" in query_type.lower():
            # Get current on-duty staff
            query = """
                SELECT 
                    e.employee_name,
                    er.role_name,
                    es.shift_start,
                    es.shift_end,
                    e.phone_number
                FROM employee_shifts es
                JOIN employees e ON es.employee_id = e.employee_id
                LEFT JOIN employee_roles er ON e.employee_id = er.employee_id
                WHERE datetime('now') BETWEEN es.shift_start AND es.shift_end
                LIMIT 10
            """
            
            async with aiosqlite.connect(DB_PATH) as db:
                cursor = await db.execute(query)
                results = await cursor.fetchall()
                
                if results:
                    staff_list = []
                    for row in results:
                        staff_list.append(f"- {row[0]} ({row[1]}): {row[2]} to {row[3]}, Phone: {row[4]}")
                    return "Currently on shift:\n" + "\n".join(staff_list)
                return "No staff information available for current shift"
                
        elif identifier:  # Specific flight or person lookup
            # Check for cleaning lead or specific role on a flight
            query = """
                SELECT 
                    fsa.employee_name,
                    fsa.service_type,
                    f.flight_number,
                    e.phone_number
                FROM flight_service_assignments fsa
                JOIN flights f ON fsa.flight_id = f.flight_id
                LEFT JOIN employees e ON e.employee_name = fsa.employee_name
                WHERE f.flight_number IN (?, ?)
                LIMIT 5
            """
            
            flight_variants = [identifier, f"UA{identifier}"]
            async with aiosqlite.connect(DB_PATH) as db:
                cursor = await db.execute(query, flight_variants)
                results = await cursor.fetchall()
                
                if results:
                    staff_list = []
                    for row in results:
                        phone = row[3] if row[3] else "Not available"
                        staff_list.append(f"- {row[0]}: {row[1]} for {row[2]}, Phone: {phone}")
                    return f"Staff assignments for {identifier}:\n" + "\n".join(staff_list)
                
        return "No staff information found for that query"
        
    except Exception as e:
        logger.error(f"Error checking staff: {e}")
        return "I encountered an error checking staff information"

@function_tool
async def get_gate_info(
    context: RunContext,
    gate_number: str
) -> str:
    """Get information about a specific gate"""
    try:
        query = """
            SELECT 
                g.gate_number,
                g.terminal,
                g.gate_type,
                f.flight_number,
                f.scheduled_departure,
                f.destination_airport_code,
                f.aircraft_type
            FROM gates g
            LEFT JOIN flights f ON g.gate_id = f.gate_id
            WHERE g.gate_number = ? OR g.gate_number LIKE ?
            ORDER BY f.scheduled_departure
            LIMIT 5
        """
        
        gate_pattern = f"%{gate_number}%"
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(query, (gate_number, gate_pattern))
            results = await cursor.fetchall()
            
            if results:
                gate_info = []
                for row in results:
                    if row[3]:  # Has flight
                        gate_info.append(
                            f"Gate {row[0]} (Terminal {row[1]}, Type: {row[2]}): "
                            f"Flight {row[3]} to {row[5]} at {row[4]}, Aircraft: {row[6]}"
                        )
                    else:
                        gate_info.append(f"Gate {row[0]} (Terminal {row[1]}, Type: {row[2]}): Currently available")
                return "\n".join(gate_info)
            
            return f"No information found for gate {gate_number}"
            
    except Exception as e:
        logger.error(f"Error getting gate info: {e}")
        return "I encountered an error retrieving gate information"

@function_tool
async def get_upcoming_flights(
    context: RunContext,
    flight_type: str = "departures",
    limit: int = 5
) -> str:
    """Get list of upcoming departures or arrivals"""
    try:
        if "departure" in flight_type.lower():
            query = """
                SELECT 
                    f.flight_number,
                    f.destination_airport_code,
                    f.scheduled_departure,
                    f.flight_status,
                    g.gate_number
                FROM flights f
                LEFT JOIN gates g ON f.gate_id = g.gate_id
                WHERE f.scheduled_departure > datetime('now')
                ORDER BY f.scheduled_departure
                LIMIT ?
            """
        else:
            query = """
                SELECT 
                    f.flight_number,
                    f.origin_airport_code,
                    f.scheduled_arrival,
                    f.flight_status,
                    g.gate_number
                FROM flights f
                LEFT JOIN gates g ON f.gate_id = g.gate_id
                WHERE f.scheduled_arrival > datetime('now')
                ORDER BY f.scheduled_arrival
                LIMIT ?
            """
        
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(query, (limit,))
            results = await cursor.fetchall()
            
            if results:
                flight_list = []
                for row in results:
                    gate = row[4] if row[4] else "TBD"
                    if "departure" in flight_type.lower():
                        flight_list.append(
                            f"- {row[0]} to {row[1]} at {row[2]}, Status: {row[3]}, Gate: {gate}"
                        )
                    else:
                        flight_list.append(
                            f"- {row[0]} from {row[1]} at {row[2]}, Status: {row[3]}, Gate: {gate}"
                        )
                
                header = "Upcoming departures:" if "departure" in flight_type.lower() else "Upcoming arrivals:"
                return f"{header}\n" + "\n".join(flight_list)
            
            return f"No upcoming {flight_type} found"
            
    except Exception as e:
        logger.error(f"Error getting upcoming flights: {e}")
        return "I encountered an error retrieving flight information"

def _format_flight_info(row) -> str:
    """Format flight information from database row"""
    flight_num = row[0]
    status = row[1]
    sched_dep = row[2]
    actual_dep = row[3] if row[3] else "Not yet departed"
    sched_arr = row[4]
    actual_arr = row[5] if row[5] else "Not yet arrived"
    gate = row[6] if row[6] else "Not assigned"
    aircraft = row[7] if row[7] else "Not specified"
    origin = row[8]
    dest = row[9]
    passengers = row[10] if row[10] else "Unknown"
    
    return (
        f"Flight {flight_num} from {origin} to {dest}\n"
        f"Status: {status}\n"
        f"Gate: {gate}\n"
        f"Aircraft: {aircraft}\n"
        f"Scheduled departure: {sched_dep}\n"
        f"Actual departure: {actual_dep}\n"
        f"Scheduled arrival: {sched_arr}\n"
        f"Passenger count: {passengers}"
    )

async def get_system_prompt() -> str:
    """Generate system prompt with database schema"""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute("SELECT sql FROM sqlite_master WHERE type='table'")
            schema_rows = await cursor.fetchall()
            schema = "\n".join([row[0] for row in schema_rows if row[0]])
            
        return f"""You are Sully, an AI assistant for airport operations staff.
You help answer questions about flights, equipment, employees, and services.

You have access to a SQLite database with the following schema:
{schema}

Key guidelines:
1. Be concise and specific in your responses
2. Use the provided functions to query the database
3. If you cannot find information, say "I don't have that information" rather than guessing
4. Handle flight numbers with or without the 'UA' prefix
5. Be aware that times are stored as timestamps
6. Focus on the most relevant information for operational staff

Common query patterns:
- Flight status: Check flights table for status, gates, departure times
- Equipment location: Join equipment and equipment_locations tables
- Employee information: Join employees, employee_roles, and employee_shifts
- Service assignments: Check flight_services and flight_service_assignments

Always prioritize accuracy and operational relevance."""
        
    except Exception as e:
        logger.error(f"Error loading schema: {e}")
        return "You are Sully, an airport operations assistant. Help staff with flight, equipment, and personnel information."

async def entrypoint(ctx: JobContext):
    """Main entry point for the agent"""
    try:
        logger.info(f"Agent starting for room {ctx.room.name}")
        
        # Get system prompt
        system_prompt = await get_system_prompt()
        
        # Create the agent with instructions and tools
        agent = Agent(
            instructions=system_prompt,
            tools=[
                query_flight_status,
                find_equipment,
                check_staff,
                get_gate_info,
                get_upcoming_flights
            ]
        )
        
        # Initialize the session with voice components
        session = AgentSession(
            vad=silero.VAD.load(),  # Voice activity detection
            stt=openai.STT(
                model="whisper-1",
                language="en"
            ),
            llm=openai.LLM(
                model="gpt-4o-mini",
                temperature=0.1  # Low temperature for more consistent responses
            ),
            tts=openai.TTS(
                model="tts-1",
                voice="alloy",
                speed=1.0
            ),
            allow_interruptions=True,
            min_interruption_duration=0.5,
            max_tool_steps=5
        )
        
        # Set up event handlers for debugging
        @session.on("user_speech_committed")
        def on_user_speech(msg: str):
            logger.info(f"User said: {msg}")
        
        @session.on("agent_speech_committed")
        def on_agent_speech(msg: str):
            logger.info(f"Agent said: {msg}")
        
        @session.on("function_calls_finished")
        def on_function_calls(calls):
            logger.info(f"Functions called: {[call.function_info.name for call in calls]}")
        
        # Start the session - this handles the room connection
        logger.info("Starting agent session and connecting to room...")
        await session.start(agent=agent, room=ctx.room)
        logger.info("Agent session started and connected to room")
        
        # Initial greeting
        logger.info("Generating initial greeting...")
        await session.generate_reply(
            instructions=(
                "Greet the user warmly as Sully, the airport operations assistant. "
                "Introduce yourself and mention that you can help with flight status, "
                "equipment locations, staff assignments, and gate information. "
                "Ask how you can help them today."
            )
        )
        
        logger.info("Agent is running and listening...")
        
    except Exception as e:
        logger.error(f"Error in agent entrypoint: {e}", exc_info=True)

if __name__ == "__main__":
    # Run the agent worker - minimal configuration as per LiveKit docs
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint
        )
    )