import sqlite3
import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from contextlib import contextmanager
import logging

logger = logging.getLogger(__name__)


class SQLiteMemory:
    """SQLite-based memory for conversations and code history"""
    
    def __init__(self, db_path: str = "code_agent_memory.db"):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize database tables"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Conversations table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT,
                    metadata TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Code memories table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS code_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT,
                    code_type TEXT,
                    language TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_session ON conversations(session_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_code_session ON code_memories(session_id)")
            
            conn.commit()
    
    @contextmanager
    def _get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def add_conversation(self, session_id: str, role: str, content: str, metadata: Dict = None):
        """Add a conversation entry"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO conversations (session_id, role, content, metadata)
                VALUES (?, ?, ?, ?)
            """, (session_id, role, content[:5000], json.dumps(metadata) if metadata else None))
            conn.commit()
    
    def get_recent_conversations(self, session_id: str, limit: int = 10) -> List[Dict]:
        """Get recent conversations"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT role, content, metadata, timestamp
                FROM conversations
                WHERE session_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (session_id, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'role': row['role'],
                    'content': row['content'],
                    'metadata': json.loads(row['metadata']) if row['metadata'] else {},
                    'timestamp': row['timestamp']
                })
            return list(reversed(results))
    
    def save_code_memory(self, session_id: str, key: str, value: str, code_type: str, language: str):
        """Save generated code to memory"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO code_memories (session_id, key, value, code_type, language)
                VALUES (?, ?, ?, ?, ?)
            """, (session_id, key, value, code_type, language))
            conn.commit()
    
    def get_code_memory(self, session_id: str, key: str = None, limit: int = 5) -> List[Dict]:
        """Get code from memory"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if key:
                cursor.execute("""
                    SELECT key, value, code_type, language, timestamp
                    FROM code_memories
                    WHERE session_id = ? AND key = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (session_id, key, limit))
            else:
                cursor.execute("""
                    SELECT key, value, code_type, language, timestamp
                    FROM code_memories
                    WHERE session_id = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (session_id, limit))
            
            results = []
            for row in cursor.fetchall():
                results.append({
                    'key': row['key'],
                    'value': row['value'],
                    'code_type': row['code_type'],
                    'language': row['language'],
                    'timestamp': row['timestamp']
                })
            return results
    
    def clear_session(self, session_id: str):
        """Clear all memory for a session"""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))
            cursor.execute("DELETE FROM code_memories WHERE session_id = ?", (session_id,))
            conn.commit()