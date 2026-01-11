"""
Chat API endpoints for real-time messaging.
"""
from uuid import UUID
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy import select, or_, and_, func
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.chat import Chat, Message
from app.core.websockets import promotion_ws_manager
from pydantic import BaseModel, Field


router = APIRouter(prefix="/chat", tags=["Chat"])


# --- Schemas ---

class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    recipient_id: UUID


class MessageResponse(BaseModel):
    id: UUID
    chat_id: UUID
    sender_id: UUID
    content: str
    is_read: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class ChatUserResponse(BaseModel):
    id: UUID
    username: str
    avatar_url: Optional[str] = None
    
    class Config:
        from_attributes = True


class ChatResponse(BaseModel):
    id: UUID
    other_user: ChatUserResponse
    last_message_text: Optional[str] = None
    last_message_at: Optional[datetime] = None
    unread_count: int = 0
    
    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    chat: ChatResponse
    messages: List[MessageResponse]


# --- Endpoints ---

@router.get("/conversations", response_model=List[ChatResponse])
async def get_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all conversations for current user."""
    result = await db.execute(
        select(Chat)
        .options(selectinload(Chat.user1), selectinload(Chat.user2))
        .where(
            or_(
                Chat.user1_id == current_user.id,
                Chat.user2_id == current_user.id
            )
        )
        .order_by(Chat.last_message_at.desc().nulls_last())
    )
    chats = result.scalars().all()
    
    conversations = []
    for chat in chats:
        # Determine who the "other" user is
        if chat.user1_id == current_user.id:
            other_user = chat.user2
            unread_count = chat.user1_unread
            user_cleared_at = chat.user1_cleared_at
        else:
            other_user = chat.user1
            unread_count = chat.user2_unread
            user_cleared_at = chat.user2_cleared_at
        
        # Skip if chat is cleared and no new messages since then
        if user_cleared_at and chat.last_message_at and chat.last_message_at <= user_cleared_at:
            continue
            
        # Also skip if no messages at all (optional, but cleaner)
        if not chat.last_message_at:
            continue
        
        conversations.append(ChatResponse(
            id=chat.id,
            other_user=ChatUserResponse(
                id=other_user.id,
                username=other_user.username,
                avatar_url=other_user.profile_image
            ),
            last_message_text=chat.last_message_text,
            last_message_at=chat.last_message_at,
            unread_count=unread_count
        ))
    
    return conversations


@router.get("/conversations/{chat_id}/messages", response_model=List[MessageResponse])
async def get_messages(
    chat_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(50, le=100),
    before: Optional[datetime] = None
):
    """Get messages for a specific chat (last 24 hours only)."""
    # Verify user is part of this chat
    result = await db.execute(
        select(Chat).where(
            Chat.id == chat_id,
            or_(
                Chat.user1_id == current_user.id,
                Chat.user2_id == current_user.id
            )
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found"
        )
    
    # Get messages from last 24 hours (or all, persistent)
    # Filter based on independent deletion
    query = select(Message).where(Message.chat_id == chat_id)
    
    # Check if chat was cleared by user
    user_cleared_at = None
    if chat.user1_id == current_user.id:
        user_cleared_at = chat.user1_cleared_at
    else:
        user_cleared_at = chat.user2_cleared_at
        
    if user_cleared_at:
        query = query.where(Message.created_at > user_cleared_at)
        
    # Filter specific deleted messages for this user
    # If I am sender, hide if deleted_by_sender is True
    # If I am recipient, hide if deleted_by_recipient is True
    # Logic:
    # (sender_id == me AND deleted_by_sender == False) OR (sender_id != me AND deleted_by_recipient == False)
    
    query = query.where(
        or_(
            and_(Message.sender_id == current_user.id, Message.deleted_by_sender == False),
            and_(Message.sender_id != current_user.id, Message.deleted_by_recipient == False)
        )
    )
    
    # Exclude global deleted (admin)
    query = query.where(Message.is_deleted == False)

    if before:
        query = query.where(Message.created_at < before)
    
    query = query.order_by(Message.created_at.desc()).limit(limit)
    
    result = await db.execute(query)
    messages = result.scalars().all()
    
    # Mark messages as read
    for msg in messages:
        if msg.sender_id != current_user.id and not msg.is_read:
            msg.is_read = True
            msg.read_at = datetime.utcnow()
    
    # Reset unread count
    if chat.user1_id == current_user.id:
        chat.user1_unread = 0
    else:
        chat.user2_unread = 0
    
    await db.commit()
    
    # Return in chronological order
    return list(reversed(messages))


@router.post("/messages", response_model=MessageResponse)
async def send_message(
    message_data: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Send a message to a user."""
    # Check recipient exists
    result = await db.execute(
        select(User).where(User.id == message_data.recipient_id)
    )
    recipient = result.scalar_one_or_none()
    
    if not recipient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recipient not found"
        )
    
    if recipient.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot send message to yourself"
        )
    
    # Find or create chat
    result = await db.execute(
        select(Chat).where(
            or_(
                and_(Chat.user1_id == current_user.id, Chat.user2_id == recipient.id),
                and_(Chat.user1_id == recipient.id, Chat.user2_id == current_user.id)
            )
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        # Create new chat
        chat = Chat(
            user1_id=current_user.id,
            user2_id=recipient.id
        )
        db.add(chat)
        await db.flush()
    else:
        # If chat exists, we might need to "unclear" it if the user had deleted it? 
        # Actually no, cleared_at is a timestamp filter. New messages are > cleared_at, so they automatically show up.
        # But we ensure last_message updates correctly.
        pass
    
    # Create message
    message = Message(
        chat_id=chat.id,
        sender_id=current_user.id,
        content=message_data.content
    )
    db.add(message)
    
    # Update chat
    chat.last_message_text = message_data.content[:200]
    chat.last_message_at = datetime.utcnow()
    
    # Increment unread for recipient
    if chat.user1_id == recipient.id:
        chat.user1_unread = (chat.user1_unread or 0) + 1
    else:
        chat.user2_unread = (chat.user2_unread or 0) + 1
    
    await db.commit()
    await db.refresh(message)
    
    # Send real-time notification to using WS
    await promotion_ws_manager.send_to_user(
        str(recipient.id),
        {
            "type": "new_message",
            "chat_id": str(chat.id),
            "message": {
                "id": str(message.id),
                "sender_id": str(current_user.id),
                "sender_username": current_user.username,
                "content": message_data.content,
                "created_at": message.created_at.isoformat()
            }
        }
    )
    
    return message


@router.get("/search-users", response_model=List[ChatUserResponse])
async def search_users(
    q: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(10, le=20)
):
    """Search users by username for starting a chat."""
    result = await db.execute(
        select(User)
        .where(
            User.username.ilike(f"%{q}%"),
            User.id != current_user.id,
            User.is_active == True
        )
        .limit(limit)
    )
    users = result.scalars().all()
    
    return [
        ChatUserResponse(
            id=user.id,
            username=user.username,
            avatar_url=user.profile_image
        )
        for user in users
    ]


@router.post("/conversations/{chat_id}/read")
async def mark_chat_read(
    chat_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Mark all messages in a chat as read."""
    result = await db.execute(
        select(Chat).where(
            Chat.id == chat_id,
            or_(
                Chat.user1_id == current_user.id,
                Chat.user2_id == current_user.id
            )
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found"
        )
    
    # Reset unread count
    if chat.user1_id == current_user.id:
        chat.user1_unread = 0
    else:
        chat.user2_unread = 0
    
    # Mark messages as read
    await db.execute(
        Message.__table__.update()
        .where(
            Message.chat_id == chat_id,
            Message.sender_id != current_user.id,
            Message.is_read == False
        )
        .values(is_read=True, read_at=datetime.utcnow())
    )
    
    await db.commit()
    
    return {"message": "Chat marked as read"}


@router.delete("/messages/{message_id}")
async def delete_message(
    message_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a message (soft delete for current user only)."""
    result = await db.execute(
        select(Message).where(Message.id == message_id)
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found"
        )
    
    # Verify user is involved
    if message.sender_id == current_user.id:
        message.deleted_by_sender = True
    else:
        # Check if they are the recipient by checking the chat
        # Actually we need to check if they are in the chat
        # But for efficiency, we can just check if they are NOT the sender, 
        # and if they are authorized to access this message (part of the chat)
        # We need to fetch chat to be sure
        result = await db.execute(
            select(Chat).where(Chat.id == message.chat_id)
        )
        chat = result.scalar_one_or_none()
        if not chat or (chat.user1_id != current_user.id and chat.user2_id != current_user.id):
             raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )
        message.deleted_by_recipient = True

    await db.commit()
    
    return {"message": "Message deleted"}


@router.delete("/conversations/{chat_id}")
async def delete_conversation(
    chat_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete an entire conversation (clears history for current user)."""
    result = await db.execute(
        select(Chat).where(
            Chat.id == chat_id,
            or_(
                Chat.user1_id == current_user.id,
                Chat.user2_id == current_user.id
            )
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found"
        )
    
    # Instead of deleting, update the cleared_at timestamp for this user
    if chat.user1_id == current_user.id:
        chat.user1_cleared_at = datetime.utcnow()
        # Also optional: Clear last message text preview for this user?
        # The model only has one `last_message_text`. 
        # For simplicity, we keep it, but it might show an "old" message until a new one comes.
        # A perfect implementation would hide it, but that requires per-user last_message_text.
        # We'll accept this minor UI quirk or handle it in frontend if needed.
    else:
        chat.user2_cleared_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": "Conversation history cleared"}
