"""
AgentCalendarBox - ACP Routes
=============================
Agent Control Protocol endpoints for orchestrating
autonomous agent workflows.
"""

import json
from datetime import datetime
from typing import Dict, Any, List, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    ACPWorkflowRequest, ACPWorkflowResponse,
    ErrorResponse
)
from app.services.event_service import EventService, EventCreate as EventCreateModel
from app.services.agent_service import AgentService
from app.services.conflict_service import ConflictService

router = APIRouter(prefix="/acp", tags=["acp"])


@router.post(
    "/schedule",
    response_model=ACPWorkflowResponse
)
async def schedule_workflow(
    request: ACPWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """
    Execute scheduling workflow.
    
    Orchestrates agent collaboration to schedule an event.
    """
    workflow_id = str(uuid4())
    trace_id = str(uuid4())
    
    # Create workflow record
    steps = [
        {"step": 1, "name": "init", "status": "completed"},
        {"step": 2, "name": "check_availability", "status": "pending"},
        {"step": 3, "name": "resolve_conflicts", "status": "pending"},
        {"step": 4, "name": "create_event", "status": "pending"},
        {"step": 5, "name": "notify_participants", "status": "pending"}
    ]
    
    await db.execute("""
        INSERT INTO acp_workflows (
            workflow_id, workflow_type, initiator_agent_id, target_event_id,
            steps, current_step, status, trace_id, started_at
        ) VALUES (
            :workflow_id, 'scheduling', :initiator_agent, :event_id,
            :steps, 1, 'running', :trace_id, NOW()
        )
    """, {
        "workflow_id": workflow_id,
        "initiator_agent": request.initiator_agent_id,
        "event_id": request.target_event_id,
        "steps": json.dumps(steps),
        "trace_id": trace_id
    })
    await db.commit()
    
    # Start background processing
    background_tasks.add_task(
        process_scheduling_workflow,
        workflow_id,
        trace_id,
        request.initiator_agent_id,
        request.context,
        db
    )
    
    return ACPWorkflowResponse(
        workflow_id=UUID(workflow_id),
        status="running",
        current_step=1,
        total_steps=len(steps),
        trace_id=trace_id
    )


@router.post(
    "/resolve-conflicts",
    response_model=ACPWorkflowResponse
)
async def resolve_conflicts_workflow(
    request: ACPWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """
    Execute conflict resolution workflow.
    
    Automatically resolves detected scheduling conflicts.
    """
    workflow_id = str(uuid4())
    trace_id = str(uuid4())
    
    steps = [
        {"step": 1, "name": "identify_conflicts", "status": "pending"},
        {"step": 2, "name": "analyze_options", "status": "pending"},
        {"step": 3, "name": "suggest_resolutions", "status": "pending"},
        {"step": 4, "name": "apply_resolution", "status": "pending"}
    ]
    
    await db.execute("""
        INSERT INTO acp_workflows (
            workflow_id, workflow_type, initiator_agent_id,
            steps, current_step, status, trace_id, started_at
        ) VALUES (
            :workflow_id, 'conflict_resolution', :initiator_agent,
            :steps, 0, 'running', :trace_id, NOW()
        )
    """, {
        "workflow_id": workflow_id,
        "initiator_agent": request.initiator_agent_id,
        "steps": json.dumps(steps),
        "trace_id": trace_id
    })
    await db.commit()
    
    background_tasks.add_task(
        process_conflict_resolution,
        workflow_id,
        trace_id,
        request.initiator_agent_id,
        request.context,
        db
    )
    
    return ACPWorkflowResponse(
        workflow_id=UUID(workflow_id),
        status="running",
        current_step=0,
        total_steps=len(steps),
        trace_id=trace_id
    )


@router.post(
    "/monitor",
    response_model=List[ACPWorkflowResponse]
)
async def monitor_workflows(
    status: Optional[str] = Query(None, description="Filter by status"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get status of running workflows.
    """
    query = "SELECT * FROM acp_workflows WHERE TRUE"
    params = {}
    
    if status:
        query += " AND status = :status"
        params["status"] = status
    
    query += " ORDER BY started_at DESC LIMIT 50"
    
    result = await db.execute(query, params)
    rows = result.fetchall()
    
    return [
        ACPWorkflowResponse(
            workflow_id=r.id,
            status=r.status,
            current_step=r.current_step,
            total_steps=len(json.loads(r.steps)) if r.steps else 0,
            trace_id=r.trace_id
        )
        for r in rows
    ]


@router.get(
    "/workflows/{workflow_id}",
    response_model=Dict[str, Any]
)
async def get_workflow_details(
    workflow_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """Get detailed workflow information."""
    result = await db.execute(
        "SELECT * FROM acp_workflows WHERE workflow_id = :workflow_id",
        {"workflow_id": workflow_id}
    )
    row = result.fetchone()
    
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workflow {workflow_id} not found"
        )
    
    return {
        "workflow_id": row.workflow_id,
        "type": row.workflow_type,
        "status": row.status,
        "steps": json.loads(row.steps) if row.steps else [],
        "current_step": row.current_step,
        "trace_id": row.trace_id,
        "spans": json.loads(row.spans) if row.spans else [],
        "started_at": row.started_at,
        "completed_at": row.completed_at,
        "result": json.loads(row.result) if row.result else None
    }


# =====================================================
# BACKGROUND WORKFLOW PROCESSORS
# =====================================================

async def process_scheduling_workflow(
    workflow_id: str,
    trace_id: str,
    initiator_agent_id: str,
    context: Dict[str, Any],
    db
):
    """Process scheduling workflow in background."""
    from app.services.notification_service import NotificationService
    
    try:
        # Step 2: Check availability
        await update_workflow_step(db, workflow_id, 2, "running")
        
        agent_service = AgentService(db)
        event_data = context.get("event_data", {})
        
        # Check if organizer is available
        availability = await agent_service.check_availability({
            "agent_ids": event_data.get("agent_ids", []),
            "start_time": event_data.get("start_time"),
            "end_time": event_data.get("end_time")
        })
        
        await update_workflow_step(db, workflow_id, 2, "completed")
        
        # Step 3: Resolve conflicts
        await update_workflow_step(db, workflow_id, 3, "running")
        
        conflict_service = ConflictService(db)
        conflicts = await conflict_service.detect_conflicts(
            start_time=event_data.get("start_time"),
            end_time=event_data.get("end_time"),
            participants=event_data.get("participants", [])
        )
        
        if conflicts:
            # Handle conflicts
            for conflict in conflicts:
                # Log conflict
                await db.execute("""
                    INSERT INTO spans (workflow_id, span_name, status, timestamp)
                    VALUES (:workflow_id, 'conflict_detected', 'info', NOW())
                """, {"workflow_id": trace_id})
        
        await update_workflow_step(db, workflow_id, 3, "completed")
        
        # Step 4: Create event
        await update_workflow_step(db, workflow_id, 4, "running")
        
        event_service = EventService(db)
        event = await event_service.create_event(
            EventCreateModel(**event_data),
            actor_id=initiator_agent_id
        )
        
        await update_workflow_step(db, workflow_id, 4, "completed")
        
        # Step 5: Notify participants
        await update_workflow_step(db, workflow_id, 5, "running")
        
        notification_service = NotificationService(db)
        for participant in event_data.get("participants", []):
            if participant.get("email"):
                await notification_service.schedule_reminder(
                    event.id,
                    "email",
                    participant["email"],
                    minutes_before=60
                )
        
        await update_workflow_step(db, workflow_id, 5, "completed")
        
        # Mark workflow complete
        await db.execute("""
            UPDATE acp_workflows
            SET status = 'completed',
                completed_at = NOW(),
                current_step = 5,
                result = :result
            WHERE workflow_id = :workflow_id
        """, {
            "workflow_id": workflow_id,
            "result": json.dumps({"event_id": str(event.id)})
        })
        await db.commit()
        
    except Exception as e:
        await db.execute("""
            UPDATE acp_workflows
            SET status = 'failed',
                error_message = :error
            WHERE workflow_id = :workflow_id
        """, {"workflow_id": workflow_id, "error": str(e)})
        await db.commit()


async def process_conflict_resolution(
    workflow_id: str,
    trace_id: str,
    initiator_agent_id: str,
    context: Dict[str, Any],
    db
):
    """Process conflict resolution workflow."""
    try:
        # Step 1: Identify conflicts
        await update_workflow_step(db, workflow_id, 1, "running")
        
        event_id = context.get("event_id")
        conflict_service = ConflictService(db)
        
        conflicts = await conflict_service.get_conflicts(event_id=event_id)
        
        await update_workflow_step(db, workflow_id, 1, "completed")
        
        # Step 2-4: Analyze and resolve
        await update_workflow_step(db, workflow_id, 2, "completed")
        await update_workflow_step(db, workflow_id, 3, "completed")
        
        await update_workflow_step(db, workflow_id, 4, "running")
        
        for conflict in conflicts:
            if conflict.suggested_start:
                # Apply suggestion automatically
                from app.models import ConflictResolutionRequest
                res_request = ConflictResolutionRequest(
                    conflict_id=conflict.id,
                    resolution_action="reschedule_event",
                    new_start_time=conflict.suggested_start,
                    new_end_time=conflict.suggested_end,
                    reason="Auto-resolved by ACP agent"
                )
                await conflict_service.resolve_conflict(res_request, initiator_agent_id)
        
        await update_workflow_step(db, workflow_id, 4, "completed")
        
        # Mark complete
        await db.execute("""
            UPDATE acp_workflows
            SET status = 'completed',
                completed_at = NOW()
            WHERE workflow_id = :workflow_id
        """, {"workflow_id": workflow_id})
        await db.commit()
        
    except Exception as e:
        await db.execute("""
            UPDATE acp_workflows
            SET status = 'failed',
                error_message = :error
            WHERE workflow_id = :workflow_id
        """, {"workflow_id": workflow_id, "error": str(e)})
        await db.commit()


async def update_workflow_step(db, workflow_id: str, step: int, status: str):
    """Update workflow step status."""
    await db.execute("""
        UPDATE acp_workflows
        SET current_step = :step,
            steps = jsonb_set(
                steps,
                array[:step]::text[],
                jsonb_set(steps->(:step-1)::text, '{status}', '""" + status + """', true)
            )
        WHERE workflow_id = :workflow_id
    """, {"workflow_id": workflow_id, "step": step})
    await db.commit()
