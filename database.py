"""
database.py — Couche d'accès SQLite.
"""
import sqlite3
from pathlib import Path


class DB:
    def __init__(self, path: str):
        self.path = path
        if not Path(path).exists():
            raise FileNotFoundError(f"BDD introuvable: {path}")

    def query(self, sql: str, params=()):
        with sqlite3.connect(self.path) as c:
            c.row_factory = sqlite3.Row
            return [dict(r) for r in c.execute(sql, params).fetchall()]

    def schema_compact(self) -> str:
        """Schéma ultra-compact pour le prompt (économie tokens)."""
        tables = self.query(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        lines = []
        for t in tables:
            n = t["name"]
            cols = self.query(f"PRAGMA table_info('{n}')")
            cnt  = self.query(f'SELECT COUNT(*) as c FROM "{n}"')[0]["c"]
            cs   = ",".join(f"{c['name']}:{c['type']}" for c in cols)
            fks  = self.query(f"PRAGMA foreign_key_list('{n}')")
            fk   = (" FK:" + ",".join(f"{f['from']}->{f['table']}.{f['to']}" for f in fks)) if fks else ""
            lines.append(f"{n}({cnt}):[{cs}]{fk}")
        return "\n".join(lines)

    def table_names(self) -> list[str]:
        return [
            t["name"]
            for t in self.query(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
