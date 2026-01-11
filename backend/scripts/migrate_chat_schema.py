import asyncio
import os
import sys

# Add parent directory to path to import app modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.core.database import engine

async def run_migration():
    print("Starting chat schema migration...")
    
    async with engine.begin() as conn:
        # Check DB type (SQLite vs Postgres)
        # SQLite doesn't support IF NOT EXISTS in ADD COLUMN easily, 
        # so we wrap in try/except or nice checking logic if needed.
        # But simple ADD COLUMN works in both if column doesn't exist.
        
        # 1. Add columns to 'chats' table
        try:
            print("Adding user1_cleared_at to chats...")
            await conn.execute(text("ALTER TABLE chats ADD COLUMN user1_cleared_at TIMESTAMP;"))
        except Exception as e:
            print(f"Skipping user1_cleared_at (might exist): {e}")

        try:
            print("Adding user2_cleared_at to chats...")
            await conn.execute(text("ALTER TABLE chats ADD COLUMN user2_cleared_at TIMESTAMP;"))
        except Exception as e:
            print(f"Skipping user2_cleared_at (might exist): {e}")
            
        # 2. Add columns to 'messages' table
        # Note: SQLite uses INTEGER or similar for Boolean, but SQLAlchemy maps it. 
        # In raw SQL, 'BOOLEAN' usually works or maps to INT/SMALLINT.
        # Postgres supports BOOLEAN.
        
        try:
            print("Adding deleted_by_sender to messages...")
            await conn.execute(text("ALTER TABLE messages ADD COLUMN deleted_by_sender BOOLEAN DEFAULT FALSE;"))
        except Exception as e:
            print(f"Skipping deleted_by_sender (might exist): {e}")
            
        try:
            print("Adding deleted_by_recipient to messages...")
            await conn.execute(text("ALTER TABLE messages ADD COLUMN deleted_by_recipient BOOLEAN DEFAULT FALSE;"))
        except Exception as e:
            print(f"Skipping deleted_by_recipient (might exist): {e}")

    print("Migration completed.")

if __name__ == "__main__":
    asyncio.run(run_migration())
