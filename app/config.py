"""
AgentCalendarBox - Configuration
================================
Application configuration settings.
"""

import os
from typing import List, Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings."""
    
    # Application
    APP_NAME: str = "AgentCalendarBox"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"  # development, staging, production
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/agentcalendar"
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_PREFIX: str = "agentcal:"
    
    # Security
    SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    API_KEY_HEADER: str = "X-API-Key"
    
    # Auth
    AUTH_ENABLED: bool = False
    ADMIN_API_KEY: Optional[str] = None
    
    # Integrations - Slack
    SLACK_ENABLED: bool = False
    SLACK_BOT_TOKEN: Optional[str] = None
    SLACK_SIGNING_SECRET: Optional[str] = None
    SLACK_DEFAULT_CHANNEL: Optional[str] = None
    
    # Integrations - Teams
    TEAMS_ENABLED: bool = False
    TEAMS_WEBHOOK_URL: Optional[str] = None
    
    # Integrations - Email
    EMAIL_ENABLED: bool = False
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_TLS: bool = True
    EMAIL_FROM: str = "calendar@agentcalendar.local"
    
    # Integrations - Google Calendar
    GOOGLE_CALENDAR_ENABLED: bool = False
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/auth/google/callback"
    
    # Integrations - Outlook
    OUTLOOK_ENABLED: bool = False
    OUTLOOK_CLIENT_ID: Optional[str] = None
    OUTLOOK_CLIENT_SECRET: Optional[str] = None
    OUTLOOK_TENANT_ID: Optional[str] = None
    
    # MCP Layer
    MCP_SLACK_WEBHOOK_SECRET: Optional[str] = None
    MCP_TEAMS_WEBHOOK_SECRET: Optional[str] = None
    MCP_EMAIL_DOMAIN_WHITELIST: List[str] = []
    
    # ACP Layer
    ACP_ENABLED: bool = True
    ACP_TRACE_ENABLED: bool = True
    ACP_DEFAULT_TIMEOUT: int = 300  # seconds
    
    # Scheduling
    TIMEZONE_DEFAULT: str = "UTC"
    DEFAULT_EVENT_DURATION: int = 60  # minutes
    MAX_EVENT_DURATION: int = 1440  # minutes (24 hours)
    CONFLICT_DETECTION_ENABLED: bool = True
    
    # Notifications
    REMINDER_CHECK_INTERVAL: int = 60  # seconds
    DIGEST_GENERATION_TIME: str = "09:00"  # Hour for daily digest
    WEEKLY_DIGEST_DAY: int = 1  # 0=Sunday, 1=Monday
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"  # json, text
    
    # Observability
    OTEL_ENABLED: bool = False
    OTEL_SERVICE_NAME: str = "agentcalendar"
    OTEL_EXPORTER_ENDPOINT: Optional[str] = None
    
    # Agent defaults
    MAX_PARTICIPANTS: int = 50
    ALLOW_WEEKEND_SCHEDULING: bool = False
    ALLOW_LATE_NIGHT_SCHEDULING: bool = False
    BUSINESS_HOURS_START: int = 7  # 7 AM
    BUSINESS_HOURS_END: int = 22  # 10 PM
    
    class Config:
        env_prefix = "AGENTCAL_"
        case_sensitive = True
        
        @classmethod
        def parse_env_var(cls, field_name: str, raw_val: str) -> any:
            """Parse environment variables."""
            if field_name in ['MCP_EMAIL_DOMAIN_WHITELIST']:
                if raw_val:
                    return [x.strip() for x in raw_val.split(',')]
            return raw_val


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get application settings."""
    return settings
