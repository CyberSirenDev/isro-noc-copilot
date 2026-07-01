"""
memory_manager.py - Persistent Conversational Memory

Manages SQLite storage of conversational turns (User/Assistant) mapped
to unique session IDs so the LLM can reference historical context.
"""

import sqlite3
import os
import uuid
import json
from datetime import datetime
from typing import List, Dict

DB_PATH = "data/conversations.db"

class MemoryManager:
    def __init__(self):
        self._init_db()

    def _init_db(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                session_id TEXT,
                role TEXT,
                content TEXT,
                timestamp TEXT
            )
        ''')
        c.execute('''
            CREATE INDEX IF NOT EXISTS idx_session_id ON messages (session_id)
        ''')
        conn.commit()
        conn.close()

    def add_message(self, session_id: str, role: str, content: str):
        """Append a single message (user or assistant) to a session."""
        if not session_id:
            return
            
        msg_id = uuid.uuid4().hex
        now = datetime.now().isoformat()
        
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "INSERT INTO messages (id, session_id, role, content, timestamp) VALUES (?, ?, ?, ?, ?)",
            (msg_id, session_id, role, content, now)
        )
        conn.commit()
        conn.close()

    def get_history(self, session_id: str, limit: int = 4) -> List[Dict]:
        """
        Fetch the last `limit` messages for this session, ordered chronologically.
        Returns a list of dicts: {"role": "...", "content": "..."}
        """
        if not session_id:
            return []
            
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # We order by timestamp DESC to get the N most recent, then reverse in Python
        # so they are chronological
        c.execute('''
            SELECT role, content 
            FROM messages 
            WHERE session_id = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        ''', (session_id, limit))
        
        rows = c.fetchall()
        conn.close()
        
        history = [{"role": row[0], "content": row[1]} for row in rows]
        history.reverse() # chronological order (oldest first)
        return history

# Singleton
_memory_manager = None
def get_memory_manager() -> MemoryManager:
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = MemoryManager()
    return _memory_manager
