"""
Application configuration using Pydantic Settings.
Loads from environment variables and .env file.
"""
from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # Application
    APP_NAME: str = "Pro Collabs"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Security
    SECRET_KEY: str = "your-super-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/procollabs"
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Razorpay
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    
    # Platform Settings
    PLATFORM_FEE_PERCENT: float = 10.0  # 10% platform fee
    
    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    
    # YouTube API
    YUBTUBE_API_KEY: str = "" # Typo in original file likely YOUTUBE
    YOUTUBE_API_KEY: str = ""

    # Twitter API
    TWITTER_BEARER_TOKEN: str = ""

    
    # Firebase
    FIREBASE_CREDENTIALS_PATH: str = ""
    
    # YouTube API
    YOUTUBE_API_KEY: str = ""
    
    # CORS
    CORS_ORIGINS: List[str] = ["*"]
    
    # Sentry
    SENTRY_DSN: Optional[str] = None
    
    # Promotion Settings
    PROMOTION_START_TIMEOUT_HOURS: int = 1
    PROMOTION_MIDPOINT_HOURS: float = 7.5
    PROMOTION_FULL_PAYOUT_HOURS: int = 15


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()
