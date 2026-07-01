import sqlite3
import os
from datetime import datetime
import threading

DB_PATH = "data/audit.db"

# Ensure data directory exists
os.makedirs("data", exist_ok=True)

_local = threading.local()

def get_db_connection():
    if not hasattr(_local, "conn"):
        _local.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
    return _local.conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            method TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            status_code INTEGER NOT NULL,
            process_time_ms REAL NOT NULL,
            client_ip TEXT NOT NULL
        )
    """)
    conn.commit()

def log_request(method: str, endpoint: str, status_code: int, process_time_ms: float, client_ip: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_logs (timestamp, method, endpoint, status_code, process_time_ms, client_ip)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (datetime.now().isoformat(), method, endpoint, status_code, process_time_ms, client_ip))
    conn.commit()

def get_logs(limit: int = 100):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM audit_logs
        ORDER BY id DESC
        LIMIT ?
    """, (limit,))
    return [dict(row) for row in cursor.fetchall()]
