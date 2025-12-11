import sqlite3
from pathlib import Path

DB_PATH = Path("notifier.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            chat_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT
        )
    """)
    conn.commit()
    conn.close()

def add_admin(chat_id: int, username: str = None, first_name: str = None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT OR REPLACE INTO admins (chat_id, username, first_name) VALUES (?, ?, ?)",
        (chat_id, username, first_name)
    )
    conn.commit()
    conn.close()

def remove_admin(chat_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM admins WHERE chat_id = ?", (chat_id,))
    conn.commit()
    conn.close()

def get_all_admins():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT chat_id, username, first_name FROM admins")
    rows = cursor.fetchall()
    conn.close()
    return rows