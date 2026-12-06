"""Apply ordered SQL migrations once, with rollback on any failure."""
from pathlib import Path

from db.connection import giao_dich


def migrate():
    directory = Path(__file__).with_name("migrations")
    with giao_dich() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(1479202611)")
        cur.execute("""CREATE TABLE IF NOT EXISTS garage_migration (
            ten TEXT PRIMARY KEY, ap_dung_luc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        cur.execute("SELECT ten FROM garage_migration")
        applied = {row["ten"] for row in cur.fetchall()}
        for path in sorted(directory.glob("*.sql")):
            if path.name not in applied:
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute("INSERT INTO garage_migration(ten) VALUES (%s)", (path.name,))


if __name__ == "__main__":
    migrate()
    print("Garage database migrations applied.")
