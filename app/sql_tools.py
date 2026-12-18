
# app/sql_tools.py

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "db" / "complaints.db"


def get_complaint_counts() -> dict:
    """
    Return counts grouped by complaint category.

    The LLM cannot provide arbitrary SQL.
    """
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute("""
            SELECT category, COUNT(*) AS total
            FROM complaints
            GROUP BY category
            ORDER BY total DESC, category ASC
        """).fetchall()

    return {
        "metric": "complaint_record_count",
        "dataset": "fictional_phone_pro_complaints",
        "counts": [
            {"category": category, "count": count}
            for category, count in rows
        ],
    }
