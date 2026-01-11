
import sqlite3
import os

DB_PATH = "procollabs.db"

def migrate():
    if not os.path.exists(DB_PATH):
        print(f"Database {DB_PATH} not found.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Get existing columns
        cursor.execute("PRAGMA table_info(promotions)")
        columns = [info[1] for info in cursor.fetchall()]
        print(f"Existing columns: {columns}")
        
        # Check and add 'meta_data'
        if 'meta_data' not in columns:
            print("Adding 'meta_data' column...")
            cursor.execute("ALTER TABLE promotions ADD COLUMN meta_data JSON")
            print("Added 'meta_data'.")
        else:
            print("'meta_data' already exists.")

        # Check and add 'content_type' (just in case)
        if 'content_type' not in columns:
            print("Adding 'content_type' column...")
            cursor.execute("ALTER TABLE promotions ADD COLUMN content_type VARCHAR(50) DEFAULT 'post'")
            print("Added 'content_type'.")
        else:
            print("'content_type' already exists.")
            
        conn.commit()
        print("Migration complete.")
        
    except Exception as e:
        print(f"Migration failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
