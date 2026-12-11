"""Persistent local document library."""

import hashlib
import re


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS library (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, text TEXT NOT NULL,
        digest TEXT NOT NULL UNIQUE, added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")


    db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS library_search USING fts5(name, text)")
    db.execute("""INSERT INTO library_search(rowid, name, text)
        SELECT id, name, text FROM library WHERE id NOT IN (SELECT rowid FROM library_search)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS library_index_insert AFTER INSERT ON library
        BEGIN INSERT INTO library_search(rowid, name, text) VALUES (new.id, new.name, new.text); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS library_index_delete AFTER DELETE ON library
        BEGIN DELETE FROM library_search WHERE rowid=old.id; END""")


def search(db, query, excluded, limit):
    terms = list(dict.fromkeys(re.findall(r"[^\W_]{3,}", query.casefold())))
    stop = {"what", "were", "the", "are", "about", "from", "find", "tell", "compare", "that", "which",
            "does", "show", "how", "this", "these", "with", "your", "document", "library", "papers",
            "test", "state", "unknown"}
    match = " OR ".join(f'"{term[:64]}"' for term in [t for t in terms if t not in stop][:20])
    if not match or limit <= 0:
        return []
    # Use parameter placeholders for selected IDs, and exclude before applying the limit.
    placeholders = ",".join("?" for _ in excluded)
    exclusion = f" AND rowid NOT IN ({placeholders})" if excluded else ""
    rows = db.execute(f"""SELECT name, text FROM library_search
        WHERE library_search MATCH ?{exclusion} ORDER BY bm25(library_search, 2.0, 1.0) LIMIT ?""",
        (match, *excluded, limit))
    return [(name, text, "") for name, text in rows]


def save(db, files):
    for name, text, image in files:
        if not text or image:
            raise ValueError("The library accepts readable documents.")
        digest = hashlib.sha256((name + "\0" + text).encode()).hexdigest()
        db.execute("INSERT OR IGNORE INTO library(name, text, digest) VALUES (?, ?, ?)",
                   (name, text, digest))


def list_documents(db):
    return [{"id": row[0], "name": row[1]} for row in
            db.execute("SELECT id, name FROM library ORDER BY id DESC")]


def load(db, ids):
    if not isinstance(ids, list) or len(ids) > 4 or any(type(key) is not int for key in ids):
        raise ValueError("Select up to four library documents.")
    documents = []
    for key in dict.fromkeys(ids):
        row = db.execute("SELECT name, text FROM library WHERE id=?", (key,)).fetchone()
        if row is None:
            raise ValueError("A selected library document is unavailable.")
        documents.append((*row, ""))
    return documents
