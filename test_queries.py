#!/usr/bin/env python3
"""
Test script for PRD sample queries
Tests the natural language query endpoint with all PRD-specified test cases
"""

import asyncio
import aiohttp
import json
from datetime import datetime

# Test queries from PRD
TEST_QUERIES = [
    "What is the status of flight UA2406?",
    "What push back tractor is assigned to flight UA1214?",
    "Who is the cleaning lead on flight UA2096 and what is their phone number?",
    "What gate is flight UA1357 at?",
    "What is the nearest pushback tractor to gate B1?",
    "What ramp team members are on break now?",
    "Show me all flights departing in the next hour",
    "What equipment is available at gate B1?",
]

async def test_query(session, query):
    """Test a single query against the API"""
    print(f"\n{'='*60}")
    print(f"Query: {query}")
    print(f"{'='*60}")
    
    try:
        async with session.post(
            'http://localhost:8000/api/nl-query',
            json={'query': query},
            timeout=30
        ) as response:
            data = await response.json()
            
            # Print response
            print(f"Response: {data.get('text_response', 'No response')}")
            print(f"Confidence: {data.get('confidence', 'Unknown')}")
            
            # Print SQL if available
            if data.get('query_result', {}).get('sql'):
                print(f"Generated SQL: {data['query_result']['sql']}")
            
            # Print result count
            if data.get('query_result', {}).get('count') is not None:
                print(f"Results found: {data['query_result']['count']}")
            
            # Check for errors
            if data.get('query_result', {}).get('error'):
                print(f"Error: {data['query_result']['error']}")
            
            return {
                'query': query,
                'success': data.get('query_result', {}).get('success', False),
                'confidence': data.get('confidence', 'low'),
                'response': data.get('text_response', ''),
                'count': data.get('query_result', {}).get('count', 0)
            }
            
    except Exception as e:
        print(f"Error testing query: {e}")
        return {
            'query': query,
            'success': False,
            'confidence': 'error',
            'response': str(e),
            'count': 0
        }

async def main():
    """Run all test queries"""
    print("Starting PRD Query Tests")
    print(f"Time: {datetime.now().isoformat()}")
    print("="*60)
    
    # Test health endpoint first
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get('http://localhost:8000/health') as response:
                health = await response.json()
                print(f"Server Status: {health['status']}")
                print(f"Services: {json.dumps(health['services'], indent=2)}")
        except Exception as e:
            print(f"Health check failed: {e}")
            print("Make sure the server is running on http://localhost:8000")
            return
        
        # Run all test queries
        results = []
        for query in TEST_QUERIES:
            result = await test_query(session, query)
            results.append(result)
            await asyncio.sleep(1)  # Rate limiting
        
        # Summary
        print("\n" + "="*60)
        print("TEST SUMMARY")
        print("="*60)
        
        successful = sum(1 for r in results if r['success'])
        high_confidence = sum(1 for r in results if r['confidence'] == 'high')
        medium_confidence = sum(1 for r in results if r['confidence'] == 'medium')
        low_confidence = sum(1 for r in results if r['confidence'] == 'low')
        
        print(f"Total queries tested: {len(results)}")
        print(f"Successful queries: {successful}/{len(results)}")
        print(f"High confidence: {high_confidence}")
        print(f"Medium confidence: {medium_confidence}")
        print(f"Low confidence: {low_confidence}")
        
        print("\nDetailed Results:")
        for i, result in enumerate(results, 1):
            status = "✓" if result['success'] else "✗"
            print(f"{i}. [{status}] {result['query'][:50]}... - Confidence: {result['confidence']}")

if __name__ == "__main__":
    asyncio.run(main())