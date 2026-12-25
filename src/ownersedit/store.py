"""Where pairs and rules are kept. Plug in your own by writing these four methods."""
from __future__ import annotations

import json
import sqlite3
from typing import Protocol


class Store(Protocol):
    """Plain JSON documents in named tables ("pairs", "notes", "rules").

    The learner never trusts a store to separate recipients: it checks every row again itself.
    """

    def put(self, table: str, key: str, doc: dict) -> None: ...
    def get(self, table: str, key: str) -> dict | None: ...
    def all(self, table: str) -> list[dict]: ...      # in the order the keys were first put
    def delete(self, table: str, key: str) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self._t: dict[str, dict[str, str]] = {}

    def put(self, table: str, key: str, doc: dict) -> None:
        self._t.setdefault(table, {})[key] = json.dumps(doc, ensure_ascii=False)

    def get(self, table: str, key: str) -> dict | None:
        raw = self._t.get(table, {}).get(key)
        return None if raw is None else json.loads(raw)

    def all(self, table: str) -> list[dict]:
        return [json.loads(v) for v in self._t.get(table, {}).values()]

    def delete(self, table: str, key: str) -> None:
        self._t.get(table, {}).pop(key, None)


class SQLiteStore:
    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path)
        self._db.execute("PRAGMA secure_delete=ON")      # forget() must really remove the text
        self._db.execute("CREATE TABLE IF NOT EXISTS docs (n INTEGER PRIMARY KEY AUTOINCREMENT, "
                         "tbl TEXT NOT NULL, key TEXT NOT NULL, doc TEXT NOT NULL, UNIQUE (tbl, key))")
        self._db.commit()

    def put(self, table: str, key: str, doc: dict) -> None:
        with self._db:
            self._db.execute("INSERT INTO docs (tbl, key, doc) VALUES (?,?,?) "
                             "ON CONFLICT (tbl, key) DO UPDATE SET doc=excluded.doc",
                             (table, key, json.dumps(doc, ensure_ascii=False)))

    def get(self, table: str, key: str) -> dict | None:
        row = self._db.execute("SELECT doc FROM docs WHERE tbl=? AND key=?", (table, key)).fetchone()
        return None if row is None else json.loads(row[0])

    def all(self, table: str) -> list[dict]:
        return [json.loads(r[0]) for r in self._db.execute("SELECT doc FROM docs WHERE tbl=? ORDER BY n", (table,))]

    def delete(self, table: str, key: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM docs WHERE tbl=? AND key=?", (table, key))

    def close(self) -> None:
        self._db.close()
