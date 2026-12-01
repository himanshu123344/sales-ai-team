import sqlite3
DB = "data/sales.db"

def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS leads(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business TEXT, website TEXT UNIQUE, email TEXT, niche TEXT, city TEXT,
            audit TEXT, subject TEXT, body TEXT,
            status TEXT DEFAULT 'new',
            sent_at TEXT, followups INTEGER DEFAULT 0)""")
        for col in ("note TEXT", "health INTEGER", "kind TEXT", "phone TEXT"):
            try:
                c.execute(f"ALTER TABLE leads ADD COLUMN {col}")
            except sqlite3.OperationalError:
                pass  # already exists
