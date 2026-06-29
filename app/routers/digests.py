"""
AgentCalendarBox - Digest Routes
================================
FastAPI routes for digest generation.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    DigestRequest, DigestResponse, 
    DigestType
)
from app.services.digest_service import DigestService, get_digest_service

router = APIRouter(prefix="/digest", tags=["digests"])


@router.post(
    "/",
    response_model=DigestResponse,
    status_code=status.HTTP_200_OK
)
async def generate_digest(
    request: DigestRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Generate a scheduling digest.
    
    - **digest_type**: daily, weekly, monthly
    """
    service = DigestService(db)
    return await service.generate_digest(request)


@router.get(
    "/",
    response_model=DigestResponse
)
async def get_digest(
    digest_type: DigestType = Query(DigestType.DAILY, description="Type of digest"),
    user_id: Optional[str] = Query(None, description="Filter by user"),
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    db: AsyncSession = Depends(get_db)
):
    """Generate digest via query parameters."""
    from datetime import datetime
    
    request = DigestRequest(
        digest_type=digest_type,
        user_id=user_id,
        start_date=datetime.fromisoformat(start_date) if start_date else None,
        end_date=datetime.fromisoformat(end_date) if end_date else None
    )
    
    service = DigestService(db)
    return await service.generate_digest(request)
