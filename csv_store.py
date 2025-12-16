from __future__ import annotations
import os
import csv
import sqlite3
from typing import Iterable
from lead_models import Lead, CSV_COLUMNS

def _index_db_path(csv_path: str) -> str:
    base = os.path.dirname(os.path.abspath(csv_path)) or "."
    return os.path.join(base, "indiamart_leads_index.db")

def init_index(csv_path: str) -> sqlite3.Connection:
    con = sqlite3.connect(_index_db_path(csv_path))
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS seen (
            message_id TEXT,
            imap_uid INTEGER,
            PRIMARY KEY(message_id, imap_uid)
        )
    """)
    con.commit()
    return con

def already_seen(con: sqlite3.Connection, message_id: str, uid: int) -> bool:
    cur = con.cursor()
    cur.execute("SELECT 1 FROM seen WHERE message_id=? AND imap_uid=?", (message_id, uid))
    return cur.fetchone() is not None

def mark_seen(con: sqlite3.Connection, message_id: str, uid: int) -> None:
    cur = con.cursor()
    cur.execute("INSERT OR IGNORE INTO seen(message_id, imap_uid) VALUES (?,?)", (message_id, uid))
    con.commit()

def append_leads_to_csv(csv_path: str, leads: Iterable[Lead]) -> int:
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    file_exists = os.path.exists(csv_path)

    written = 0
    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        if not file_exists:
            w.writeheader()
        for lead in leads:
            w.writerow(lead.to_csv_row())
            written += 1
    return written
