import sqlite3
import os

DB_PATH = "mock_server.db"

def init_db():
    """Initializes the SQLite database and ensures the table exists."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS server_config (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            json_content TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def save_config(json_str: str):
    """Saves the configuration JSON to the database, keeping only the latest active config."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM server_config")
    cursor.execute("INSERT INTO server_config (json_content) VALUES (?)", (json_str,))
    conn.commit()
    conn.close()

def load_latest_config() -> str:
    """Loads the latest configuration JSON from the database."""
    if not os.path.exists(DB_PATH):
        return None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT json_content FROM server_config ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None
    except sqlite3.OperationalError:
        # Table might not exist yet if db was not initialized
        return None
