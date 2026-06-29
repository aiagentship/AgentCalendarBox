"""
AgentCalendarBox - MCP Routes
=============================
Multi-Channel Processing endpoints for ingesting
scheduling requests from Slack, Teams, Email, etc.
"""

import hashlib
import hmac
import json
from datetime import datetime
from typing import Dict, Any, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import MCPRequest, MCPResponse, EventCreate, SourceChannel
from app.services.event_service import EventService, EventCreate as EventCreateModel

router = APIRouter(prefix="/mcp", tags=["mcp"])


@router.post(
    "/slack",
    response_model=MCPResponse
)
async def process_slack_request(
    request: Request,
    x_slack_signature: Optional[str] = Header(None),
    x_slack_timestamp: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Process incoming Slack message.
    
    Accepts scheduling requests from Slack and normalizes them.
    """
    try:
        body = await request.body()
        payload = json.loads(body)
        
        # Extract message text
        text = payload.get("text", "")
        channel_id = payload.get("channel_id", "")
        user_id = payload.get("user_id", "")
        
        # Parse intent from message
        parsed = await parse_nlp(text)
        
        # Create MCP request record
        mcp_id = uuid4()
        await db.execute("""
            INSERT INTO mcp_requests (
                request_id, channel, channel_id, raw_payload,
                parsed_intent, parsed_data, extracted_title,
                extracted_time, extracted_participants,
                confidence_score, status
            ) VALUES (
                :request_id, 'slack', :channel_id, :raw_payload,
                :parsed_intent, :parsed_data, :extracted_title,
                :extracted_time, :extracted_participants,
                :confidence, 'parsing'
            )
        """, {
            "request_id": str(mcp_id),
            "channel_id": channel_id,
            "raw_payload": json.dumps(payload),
            "parsed_intent": parsed.get("intent"),
            "parsed_data": json.dumps(parsed),
            "extracted_title": parsed.get("title"),
            "extracted_time": parsed.get("start_time"),
            "extracted_participants": json.dumps(parsed.get("participants", [])),
            "confidence": parsed.get("confidence", 0.5)
        })
        await db.commit()
        
        # If high confidence, auto-create event
        event_id = None
        if parsed.get("confidence", 0) > 0.8 and parsed.get("intent") == "create_event":
            try:
                from datetime import datetime
                event_service = EventService(db)
                event_data = EventCreateModel(
                    title=parsed.get("title", "Untitled Event"),
                    start_time=datetime.fromisoformat(parsed["start_time"]) if parsed.get("start_time") else datetime.utcnow(),
                    end_time=datetime.fromisoformat(parsed.get("end_time", parsed["start_time"])) if parsed.get("end_time") else (datetime.fromisoformat(parsed["start_time"]) if parsed.get("start_time") else datetime.utcnow()) + __import__('datetime').timedelta(hours=1),
                    description=f"Created from Slack by {user_id}\nOriginal: {text}",
                    source=SourceChannel.SLACK
                )
                event = await event_service.create_event(event_data, f"slack:{user_id}")
                event_id = event.id
                
                await db.execute("""
                    UPDATE mcp_requests
                    SET event_id = :event_id, status = 'completed', processed_at = NOW()
                    WHERE request_id = :request_id
                """, {"event_id": event_id, "request_id": str(mcp_id)})
                await db.commit()
                
            except Exception as e:
                await db.execute("""
                    UPDATE mcp_requests
                    SET status = 'failed', error_message = :error
                    WHERE request_id = :request_id
                """, {"error": str(e), "request_id": str(mcp_id)})
                await db.commit()
        
        return MCPResponse(
            request_id=mcp_id,
            status="processing",
            parsed_intent=parsed.get("intent", "unknown"),
            extracted_data=parsed,
            confidence_score=parsed.get("confidence", 0.5),
            event_id=event_id,
            response_message=f"Parsed intent: {parsed.get('intent', 'unknown')}"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to process Slack request: {str(e)}"
        )


@router.post(
    "/email",
    response_model=MCPResponse
)
async def process_email_request(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Process incoming email scheduling request.
    """
    try:
        body = await request.json()
        
        # Extract email fields
        subject = body.get("subject", "")
        text = body.get("text", "")
        sender = body.get("from", "")
        
        # Parse scheduling intent from email
        parsed = await parse_nlp(subject + " " + text)
        
        mcp_id = uuid4()
        
        await db.execute("""
            INSERT INTO mcp_requests (
                request_id, channel, channel_id, raw_payload,
                parsed_intent, extracted_title, confidence_score
            ) VALUES (
                :request_id, 'email', :sender, :raw_payload,
                :intent, :title, :confidence
            )
        """, {
            "request_id": str(mcp_id),
            "sender": sender,
            "raw_payload": json.dumps(body),
            "intent": parsed.get("intent"),
            "title": parsed.get("title", subject),
            "confidence": parsed.get("confidence", 0.5)
        })
        await db.commit()
        
        return MCPResponse(
            request_id=mcp_id,
            status="received",
            parsed_intent=parsed.get("intent", "unknown"),
            extracted_data=parsed,
            confidence_score=parsed.get("confidence", 0.5),
            response_message="Email request received and queued for processing"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to process email: {str(e)}"
        )


@router.post(
    "/teams",
    response_model=MCPResponse
)
async def process_teams_request(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Process incoming Microsoft Teams message.
    """
    try:
        body = await request.json()
        
        text = body.get("text", "")
        conversation = body.get("conversation", {}).get("id", "")
        
        parsed = await parse_nlp(text)
        
        mcp_id = uuid4()
        
        await db.execute("""
            INSERT INTO mcp_requests (
                request_id, channel, channel_id, raw_payload,
                parsed_intent, confidence_score
            ) VALUES (
                :request_id, 'teams', :conversation, :raw_payload,
                :intent, :confidence
            )
        """, {
            "request_id": str(mcp_id),
            "conversation": conversation,
            "raw_payload": json.dumps(body),
            "intent": parsed.get("intent"),
            "confidence": parsed.get("confidence", 0.5)
        })
        await db.commit()
        
        return MCPResponse(
            request_id=mcp_id,
            status="received",
            parsed_intent=parsed.get("intent", "unknown"),
            extracted_data=parsed,
            confidence_score=parsed.get("confidence", 0.5),
            response_message="Teams request received and queued"
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to process Teams request: {str(e)}"
        )


@router.get(
    "/requests",
    response_model=List[Dict[str, Any]]
)
async def list_mcp_requests(
    status: Optional[str] = Query(None),
    channel: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    """List MCP requests."""
    query = "SELECT * FROM mcp_requests WHERE TRUE"
    params = {}
    
    if status:
        query += " AND status = :status"
        params["status"] = status
    
    if channel:
        query += " AND channel = :channel"
        params["channel"] = channel
    
    query += " ORDER BY received_at DESC LIMIT 100"
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    return [{k: getattr(r, k) for k in r.keys()} for r in rows]


async def parse_nlp(text: str) -> Dict[str, Any]:
    """
    Parse natural language scheduling request.
    
    Simple rule-based NLP - can be replaced with LLM.
    """
    import re
    from datetime import datetime, timedelta
    
    text_lower = text.lower()
    result = {
        "intent": "unknown",
        "confidence": 0.0,
        "title": None,
        "start_time": None,
        "end_time": None,
        "participants": []
    }
    
    # Detect intent
    if any(word in text_lower for word in ["schedule", "book", "create", "set up"]):
        result["intent"] = "create_event"
        result["confidence"] = 0.7
    elif any(word in text_lower for word in ["cancel", "delete", "remove"]):
        result["intent"] = "delete_event"
        result["confidence"] = 0.7
    elif any(word in text_lower for word in ["when", "available", "free", "schedule"]):
        result["intent"] = "query_availability"
        result["confidence"] = 0.6
    
    # Extract title (after common keywords)
    title_patterns = [
        r"(?:schedule|book|create|set up)\s+(?:a|an|the)?\s*(?:meeting|demo|call|sync)?\s*(?:with|for)?\s*(.+?)(?:\s+(?:on|at|tomorrow|today)|$)",
        r'"([^"]+)"',
    ]
    
    for pattern in title_patterns:
        match = re.search(pattern, text_lower)
        if match:
            result["title"] = match.group(1).strip().title()
            result["confidence"] += 0.1
            break
    
    # Extract date/time
    # Simple patterns
    now = datetime.utcnow()
    
    if "tomorrow" in text_lower:
        date = now + timedelta(days=1)
        result["start_time"] = date.replace(hour=10, minute=0).isoformat()
        result["confidence"] += 0.1
    elif "today" in text_lower:
        result["start_time"] = now.replace(hour=14, minute=0).isoformat()
        result["confidence"] += 0.1
    elif "next week" in text_lower:
        date = now + timedelta(days=7)
        result["start_time"] = date.replace(hour=10, minute=0).isoformat()
        result["confidence"] += 0.1
    
    # Try ISO date extraction
    iso_date = re.search(r'\d{4}-\d{2}-\d{2}', text)
    if iso_date:
        try:
            date = datetime.fromisoformat(iso_date.group())
            time_match = re.search(r'(\d{1,2}):(\d{2})', text)
            if time_match:
                date = date.replace(
                    hour=int(time_match.group(1)),
                    minute=int(time_match.group(2))
                )
            result["start_time"] = date.isoformat()
            result["confidence"] += 0.2
        except:
            pass
    
    # Default duration: 1 hour
    if result["start_time"]:
        start = datetime.fromisoformat(result["start_time"])
        result["end_time"] = (start + timedelta(hours=1)).isoformat()
    
    return result
