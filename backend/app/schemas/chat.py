"""
Chat Pydantic schemas for messaging.
"""
from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict

from app.schemas.user import UserPublicProfile


# ============= Message Schemas =============

class MessageCreate(BaseModel):
    """Schema for creating a message."""
    content: str = Field(..., min_length=1, max_length=2000)
    attachment_url: Optional[str] = None
    attachment_type: Optional[str] = None  # image, video


class MessageResponse(BaseModel):
    """Schema for message response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    chat_id: UUID
    sender_id: UUID
    content: str
    attachment_url: Optional[str]
    attachment_type: Optional[str]
    is_read: bool
    created_at: datetime
    read_at: Optional[datetime]


# ============= Chat Schemas =============

class ChatCreate(BaseModel):
    """Schema for creating/initiating a chat."""
    recipient_id: UUID
    initial_message: Optional[str] = None


class ChatResponse(BaseModel):
    """Schema for chat response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    user1_id: UUID
    user2_id: UUID
    last_message_text: Optional[str]
    last_message_at: Optional[datetime]
    unread_count: int = 0
    other_user: Optional[UserPublicProfile] = None
    created_at: datetime
    updated_at: datetime


class ChatListResponse(BaseModel):
    """Schema for paginated chat list."""
    chats: List[ChatResponse]
    total: int
    page: int
    per_page: int


class ChatMessagesResponse(BaseModel):
    """Schema for paginated messages in a chat."""
    messages: List[MessageResponse]
    total: int
    page: int
    per_page: int


# ============= Block Schemas =============

class BlockCreate(BaseModel):
    """Schema for blocking a user."""
    blocked_id: UUID
    reason: Optional[str] = None


class BlockResponse(BaseModel):
    """Schema for block response."""
    model_config = ConfigDict(from_attributes=True)
    
    id: UUID
    blocker_id: UUID
    blocked_id: UUID
    reason: Optional[str]
    is_admin_block: bool
    created_at: datetime


class BlockListResponse(BaseModel):
    """Schema for list of blocked users."""
    blocks: List[BlockResponse]
    total: int


# ============= WebSocket Message Schemas =============

class WSMessage(BaseModel):
    """Schema for WebSocket message."""
    type: str  # "message", "typing", "read"
    data: dict
