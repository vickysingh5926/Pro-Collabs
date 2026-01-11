"""
WebSocket manager for real-time promotion updates and notifications.
"""
from typing import Dict, Set, Optional
from fastapi import WebSocket
from datetime import datetime
import json


class PromotionWebSocketManager:
    """Manages WebSocket connections for promotion updates and notifications."""
    
    def __init__(self):
        # Map of user_id to their WebSocket connections
        self.active_connections: Dict[str, Set[WebSocket]] = {}
    
    async def connect(self, websocket: WebSocket, user_id: str):
        """Accept a new WebSocket connection."""
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = set()
        self.active_connections[user_id].add(websocket)
        print(f"[WS] User {user_id} connected. Total connections: {sum(len(v) for v in self.active_connections.values())}")
    
    def disconnect(self, websocket: WebSocket, user_id: str):
        """Remove a WebSocket connection."""
        if user_id in self.active_connections:
            self.active_connections[user_id].discard(websocket)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
        print(f"[WS] User {user_id} disconnected.")
    
    async def broadcast_to_all(self, message: dict):
        """Broadcast a message to all connected clients."""
        disconnected = []
        for user_id, connections in self.active_connections.items():
            for websocket in connections:
                try:
                    await websocket.send_json(message)
                except Exception:
                    disconnected.append((user_id, websocket))
        
        # Clean up disconnected
        for user_id, ws in disconnected:
            self.disconnect(ws, user_id)
    
    async def send_to_user(self, user_id: str, message: dict):
        """Send a message to a specific user."""
        if user_id in self.active_connections:
            disconnected = []
            for websocket in self.active_connections[user_id]:
                try:
                    await websocket.send_json(message)
                    print(f"[WS] Sent to user {user_id}: {message.get('type')}")
                except Exception:
                    disconnected.append(websocket)
            
            for ws in disconnected:
                self.disconnect(ws, user_id)
    
    async def send_notification(
        self, 
        user_id: str, 
        title: str, 
        message: str, 
        notification_type: str = "info",
        data: Optional[dict] = None
    ):
        """Send a notification to a specific user."""
        notification = {
            "type": "notification",
            "notification_type": notification_type,  # "promotion_request", "started", "cancelled", "info"
            "title": title,
            "message": message,
            "data": data or {},
            "timestamp": datetime.utcnow().isoformat()
        }
        
        # Debug: Check if user is connected
        is_connected = str(user_id) in self.active_connections
        print(f"[WS] Sending notification to user {user_id}: connected={is_connected}, title='{title}'")
        print(f"[WS] Active connections: {list(self.active_connections.keys())}")
        
        await self.send_to_user(str(user_id), notification)
    
    async def notify_promotion_updated(self, promotion_id: str, action: str, user_ids: list = None):
        """Notify clients that a promotion was updated."""
        message = {
            "type": "promotion_updated",
            "promotion_id": promotion_id,
            "action": action  # "accepted", "started", "cancelled", etc.
        }
        
        if user_ids:
            # Only notify specific users
            for user_id in user_ids:
                await self.send_to_user(str(user_id), message)
        else:
            # Broadcast to all
            await self.broadcast_to_all(message)


# Global instance
promotion_ws_manager = PromotionWebSocketManager()
