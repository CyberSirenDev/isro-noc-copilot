"""
task_manager.py - Asynchronous Background Task Manager for Copilot

Handles queuing, state management, and execution of long-running LLM tasks.
Uses SQLite for state persistence and an asyncio Queue for the worker pool.
"""

import asyncio
import sqlite3
import uuid
import json
from datetime import datetime
from typing import Dict, Any, Optional

DB_PATH = "data/tasks.db"

class TaskManager:
    def __init__(self):
        self._init_db()
        self.queue = asyncio.Queue()
        self.worker_task: Optional[asyncio.Task] = None

    def _init_db(self):
        import os
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                session_id TEXT,
                status TEXT,
                query TEXT,
                created_at TEXT,
                updated_at TEXT,
                result TEXT
            )
        ''')
        conn.commit()
        conn.close()

    def submit_task(self, query: str, session_id: str) -> str:
        """Submit a new Copilot task and return its ID."""
        task_id = f"TASK-{uuid.uuid4().hex[:6].upper()}"
        now = datetime.now().isoformat()
        
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute(
            "INSERT INTO tasks (id, session_id, status, query, created_at, updated_at, result) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task_id, session_id, "QUEUED", query, now, now, None)
        )
        conn.commit()
        conn.close()
        
        # Enqueue for the background worker
        self.queue.put_nowait(task_id)
        return task_id

    def update_task_status(self, task_id: str, status: str, result: Optional[Dict] = None):
        """Update task status in DB."""
        now = datetime.now().isoformat()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        if result is not None:
            c.execute(
                "UPDATE tasks SET status = ?, updated_at = ?, result = ? WHERE id = ?",
                (status, now, json.dumps(result), task_id)
            )
        else:
            c.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, task_id)
            )
        conn.commit()
        conn.close()

    def get_task(self, task_id: str) -> Optional[Dict]:
        """Retrieve task details from DB."""
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id, session_id, status, query, created_at, updated_at, result FROM tasks WHERE id = ?", (task_id,))
        row = c.fetchone()
        conn.close()
        
        if not row:
            return None
            
        return {
            "id": row[0],
            "session_id": row[1],
            "status": row[2],
            "query": row[3],
            "created_at": row[4],
            "updated_at": row[5],
            "result": json.loads(row[6]) if row[6] else None
        }

    async def _worker_loop(self):
        """Background worker that pulls tasks and executes them sequentially."""
        from backend.main import get_copilot, get_rag
        from simulation.telemetry_simulator import FAULT_STATE
        from llm.memory_manager import get_memory_manager
        
        copilot = get_copilot()
        rag = get_rag()
        mem = get_memory_manager()
        
        while True:
            task_id = await self.queue.get()
            try:
                task_data = self.get_task(task_id)
                if not task_data:
                    continue
                    
                
                query = task_data["query"]
                session_id = task_data["session_id"]
                
                # State: GATHERING_CONTEXT
                self.update_task_status(task_id, "GATHERING_CONTEXT")
                # Simulate tiny delay for UI realism
                await asyncio.sleep(1)
                
                # Build context
                network_state = json.dumps({"active_faults": FAULT_STATE.get_all()})
                retrieved_context, _ = rag.retrieve(query, n_results=3)
                
                # State: REASONING
                self.update_task_status(task_id, "REASONING")
                
                # Execute inference (Run in threadpool to not block asyncio loop!)
                result = await asyncio.to_thread(copilot.answer_query, query, network_state, retrieved_context, session_id)
                
                # Log assistant response to memory as valid JSON
                ans_text = json.dumps(result)
                mem.add_message(session_id, "assistant", ans_text)
                
                # State: COMPLETED
                self.update_task_status(task_id, "COMPLETED", result)
                
            except Exception as e:
                print(f"[TaskManager] Error executing task {task_id}: {e}")
                self.update_task_status(task_id, "FAILED", {"error": str(e)})
            finally:
                self.queue.task_done()

    def start_worker(self):
        """Start the background worker if not already running."""
        if self.worker_task is None:
            self.worker_task = asyncio.create_task(self._worker_loop())

# Singleton
_task_manager = None
def get_task_manager() -> TaskManager:
    global _task_manager
    if _task_manager is None:
        _task_manager = TaskManager()
    return _task_manager
