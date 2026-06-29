"""
AgentCalendarBox - Health Check
===============================
FastAPI routes for health monitoring.
"""

from typing import Dict, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    """
    Quick health check endpoint.
    """
    return {
        "status": "healthy",
        "service": "AgentCalendarBox",
        "version": "1.0.0"
    }


@router.get("/health/ready")
async def readiness_check(db: AsyncSession = Depends(get_db)):
    """
    Readiness probe - checks database connectivity.
    """
    try:
        # Test database connection
        await db.execute("SELECT 1")
        
        return {
            "status": "ready",
            "checks": {
                "database": "connected",
                "postgres": "connected"
            }
        }
    except Exception as e:
        return {
            "status": "not_ready",
            "checks": {
                "database": "disconnected",
                "error": str(e)
            }
        }


@router.get("/health/live")
async def liveness_check():
    """
    Liveness probe - confirms service is running.
    """
    return {
        "status": "alive",
        "uptime": "running"
    }


@router.get("/health/db")
async def database_health(db: AsyncSession = Depends(get_db)):
    """
    Detailed database health metrics.
    """
    try:
        # Get table counts
        tables_result = await db.execute("""
            SELECT 
                'events' as table_name, COUNT(*) as count FROM events
            UNION ALL
            SELECT 'agents', COUNT(*) FROM agents
            UNION ALL
            SELECT 'conflicts', COUNT(*) FROM conflicts
            UNION ALL
            SELECT 'notifications', COUNT(*) FROM notifications
            UNION ALL
            SELECT 'audit_log', COUNT(*) FROM audit_log
        """)
        
        counts = {r.table_name: r.count for r in tables_result.fetchall()}
        
        return {
            "status": "connected",
            "tables": counts
        }
    except Exception as e:
        return {
            "status": "error",
            "error": str(e)
        }
