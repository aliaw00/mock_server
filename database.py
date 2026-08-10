import sqlite3
import os

from logger import logger

DB_PATH = "mock_server.db"

def init_db():
    """Initializes the SQLite database and ensures the table exists."""
    logger.info("Initializing database", {"db_path": DB_PATH})
    
    try:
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
        logger.info("Database initialized successfully", {"db_path": DB_PATH})
    except Exception as e:
        logger.error("Failed to initialize database", {"db_path": DB_PATH, "error": str(e)}, exc_info=True)
        raise

def save_config(json_str: str):
    """Saves the configuration JSON to the database, keeping only the latest active config."""
    logger.info("Saving configuration to database", {"content_length": len(json_str)})
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM server_config")
        cursor.execute("INSERT INTO server_config (json_content) VALUES (?)", (json_str,))
        conn.commit()
        conn.close()
        logger.info("Configuration saved successfully")
    except Exception as e:
        logger.error("Failed to save configuration", {"error": str(e)}, exc_info=True)
        raise

def load_latest_config() -> str:
    """Loads the latest configuration JSON from the database."""
    logger.info("Loading latest configuration from database", {"db_path": DB_PATH})
    
    if not os.path.exists(DB_PATH):
        logger.info("Database file does not exist", {"db_path": DB_PATH})
        return None
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT json_content FROM server_config ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        conn.close()
        
        if row:
            logger.info("Configuration loaded from database", {"content_length": len(row[0])})
        else:
            logger.info("No configuration found in database")
        
        return row[0] if row else None
    except sqlite3.OperationalError as e:
        # Table might not exist yet if db was not initialized
        logger.warning("Database table not found", {"error": str(e)})
        return None
    except Exception as e:
        logger.error("Failed to load configuration from database", {"error": str(e)}, exc_info=True)
        return None
