# -*- coding: utf-8 -*-
"""Xianyu order database for AI customer service"""

import sqlite3, json, time, os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orders.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_name TEXT,
            buyer_id TEXT,
            chat_id TEXT,
            status TEXT DEFAULT 'pending',
            product_type TEXT DEFAULT 'grindr',
            country TEXT,
            email TEXT,
            password TEXT,
            phone TEXT,
            created_at TEXT,
            paid_at TEXT,
            delivered_at TEXT,
            notes TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chat_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buyer_id TEXT,
            chat_id TEXT,
            role TEXT,
            content TEXT,
            timestamp TEXT
        )
    """)
    conn.commit()
    conn.close()

def create_order(buyer_name="", buyer_id="", chat_id="", country="england"):
    conn = get_db()
    now = datetime.now().isoformat()
    c = conn.execute(
        "INSERT INTO orders (buyer_name,buyer_id,chat_id,country,created_at) VALUES (?,?,?,?,?)",
        (buyer_name, buyer_id, chat_id, country, now)
    )
    order_id = c.lastrowid
    conn.commit()
    conn.close()
    return order_id

def update_order(order_id, **kwargs):
    conn = get_db()
    sets = ", ".join(f"{k}=?" for k in kwargs)
    vals = list(kwargs.values()) + [order_id]
    conn.execute(f"UPDATE orders SET {sets} WHERE id=?", vals)
    conn.commit()
    conn.close()

def get_order(order_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def get_pending_orders():
    conn = get_db()
    rows = conn.execute("SELECT * FROM orders WHERE status IN ('pending','paid') ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def log_chat(buyer_id, chat_id, role, content):
    conn = get_db()
    conn.execute(
        "INSERT INTO chat_log (buyer_id,chat_id,role,content,timestamp) VALUES (?,?,?,?,?)",
        (buyer_id, chat_id, role, content, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

def get_chat_history(buyer_id, limit=20):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM chat_log WHERE buyer_id=? ORDER BY id DESC LIMIT ?",
        (buyer_id, limit)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]

init_db()
print("[OK] Database initialized")
