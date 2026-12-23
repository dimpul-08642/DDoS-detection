import os
import sqlite3

DB_PATH = "data/ddos.db"

def connect():
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def create_tables():
    conn = connect()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS predictions (
        id INTEGER PRIMARY KEY, time TEXT, src_ip TEXT,
        prediction INTEGER, actual INTEGER, probability REAL);
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY, time TEXT, src_ip TEXT, message TEXT);
    CREATE TABLE IF NOT EXISTS blocked_ips (
        src_ip TEXT PRIMARY KEY, time TEXT, reason TEXT);
    CREATE TABLE IF NOT EXISTS metrics (
        id INTEGER PRIMARY KEY, time TEXT,
        latency_ms REAL, throughput REAL);
    """)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    create_tables()
    conn = connect()
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    print("Tables:", [r[0] for r in rows])
    conn.close()