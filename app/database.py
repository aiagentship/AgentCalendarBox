"""
AgentCalendarBox - Database Layer
=================================
Database connection and session management.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine
)
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool

from app.config import settings

# Create async engine
engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=settings.DATABASE_POOL_SIZE,
    max_overflow=settings.DATABASE_MAX_OVERFLOW,
    echo=settings.DEBUG,
    pool_pre_ping=True,
)

# Create test engine (no pooling for tests)
null_pool_engine = create_async_engine(
    settings.DATABASE_URL,
    poolclass=NullPool,
    echo=False,
)

# Create session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

# Test session factory
AsyncSessionLocalTest = async_sessionmaker(
    null_pool_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

# Declarative base for models
Base = declarative_base()


async def init_db() -> None:
    """Initialize database tables."""
    async with engine.begin() as conn:
        # await conn.run_sync(Base.metadata.create_all)
        pass  # Tables created via migrations


async def close_db() -> None:
    """Close database connections."""
    await engine.dispose()


@asynccontextmanager
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Get database session with automatic cleanup."""
    session = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database sessions."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


class DatabaseContext:
    """Context manager for database operations with actor tracking."""
    
    def __init__(
        self,
        actor_id: Optional[str] = None,
        actor_type: str = "system",
        source: str = "api"
    ):
        self.actor_id = actor_id or "anonymous"
        self.actor_type = actor_type
        self.source = source
        self.session: Optional[AsyncSession] = None
    
    async def __aenter__(self) -> AsyncSession:
        self.session = AsyncSessionLocal()
        
        # Set actor context for audit triggers
        await self.session.execute(
            f"SET LOCAL app.current_actor_id = '{self.actor_id}'"
        )
        await self.session.execute(
            f"SET LOCAL app.current_actor_type = '{self.actor_type}'"
        )
        await self.session.execute(
            f"SET LOCAL app.current_source = '{self.source}'"
        )
        
        return self.session
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            await self.session.rollback()
        else:
            await self.session.commit()
        await self.session.close()


async def set_actor_context(
    session: AsyncSession,
    actor_id: str,
    actor_type: str = "system",
    source: str = "api"
) -> None:
    """Set actor context for audit logging."""
    await session.execute(
        f"SET LOCAL app.current_actor_id = '{actor_id}'"
    )
    await session.execute(
        f"SET LOCAL app.current_actor_type = '{actor_type}'"
    )
    await session.execute(
        f"SET LOCAL app.current_source = '{source}'"
    )
