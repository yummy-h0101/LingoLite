from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import Entry, LearnerProfile, Sense


class UserStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS vocabulary(
                term TEXT, sense_id TEXT, definition TEXT, part_of_speech TEXT,
                source TEXT, saved_at TEXT, PRIMARY KEY(term,sense_id));
            CREATE TABLE IF NOT EXISTS familiarity(
                term TEXT PRIMARY KEY, feedback TEXT, lookup_count INTEGER DEFAULT 0);
            PRAGMA user_version=1;
        """)

    def get(self, key: str, default=None):
        row = self.db.execute("SELECT value FROM preferences WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key: str, value) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?)", (key, json.dumps(value)))

    def profile(self) -> LearnerProfile:
        values = self.get("profile", {})
        allowed = LearnerProfile.__dataclass_fields__
        return LearnerProfile(**{k: v for k, v in values.items() if k in allowed})

    def set_profile(self, profile: LearnerProfile) -> None:
        self.set("profile", asdict(profile))

    def save_word(self, entry: Entry, sense: Sense) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO vocabulary VALUES(?,?,?,?,?,?)",
                            (entry.headword, sense.id, sense.definition, sense.part_of_speech,
                             sense.source, datetime.now(timezone.utc).isoformat()))

    def vocabulary(self) -> list[dict]:
        return [dict(row) for row in self.db.execute("SELECT * FROM vocabulary ORDER BY saved_at DESC")]

    def remove_word(self, term: str, sense_id: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM vocabulary WHERE term=? AND sense_id=?", (term, sense_id))

    def record_lookup(self, term: str) -> None:
        with self.db:
            self.db.execute("""INSERT INTO familiarity(term,lookup_count) VALUES(?,1)
                ON CONFLICT(term) DO UPDATE SET lookup_count=lookup_count+1""", (term,))

    def set_feedback(self, term: str, feedback: str) -> None:
        if feedback not in ("known", "learning", "difficult"):
            raise ValueError("Invalid feedback")
        with self.db:
            self.db.execute("""INSERT INTO familiarity(term,feedback) VALUES(?,?)
                ON CONFLICT(term) DO UPDATE SET feedback=excluded.feedback""", (term, feedback))

    def feedback(self, term: str) -> str | None:
        row = self.db.execute("SELECT feedback FROM familiarity WHERE term=?", (term,)).fetchone()
        return row[0] if row else None

    def export(self, path: Path) -> None:
        payload = {"schema_version": 1, "vocabulary": self.vocabulary(),
                   "familiarity": [dict(r) for r in self.db.execute("SELECT * FROM familiarity")],
                   "profile": asdict(self.profile())}
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def delete_learning_data(self) -> None:
        with self.db:
            self.db.execute("DELETE FROM vocabulary")
            self.db.execute("DELETE FROM familiarity")
        self.db.execute("VACUUM")

    def close(self) -> None:
        self.db.close()

