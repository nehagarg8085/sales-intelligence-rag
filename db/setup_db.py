
# db/setup_db.py

import sqlite3
from pathlib import Path

DB_PATH = Path("db/complaints.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

complaints = [
    ("camera", "Blurry night photos"),
    ("camera", "Camera struggles in low light"),
    ("camera", "Photos appear too soft"),
    ("battery", "Battery drains quickly"),
    ("battery", "Battery life is disappointing"),
    ("pricing", "Phone is too expensive"),
    ("pricing", "Upgrade price is too high"),
    ("camera", "Slow camera shutter"),
]

with sqlite3.connect(DB_PATH) as connection:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            description TEXT NOT NULL
        )
    """)

    connection.execute("DELETE FROM complaints")

    connection.executemany(
        """
        INSERT INTO complaints (category, description)
        VALUES (?, ?)
        """,
        complaints,
    )

print("Created fictional complaints database.")
