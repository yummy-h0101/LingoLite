from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from .learner_quality import is_withdrawn_learner_definition
from .models import Entry, LearnerProfile, Sense


@dataclass(frozen=True)
class ReadingNote:
    source_text: str
    start: int
    end: int
    definition: str
    source: str = ""

    @property
    def term(self):
        return self.source_text[self.start:self.end]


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
        """)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 2:
            self.db.executescript("""
                BEGIN;
                CREATE TABLE IF NOT EXISTS reading_notes(
                    source_text TEXT NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL,
                    definition TEXT NOT NULL, source TEXT NOT NULL, saved_at TEXT NOT NULL,
                    PRIMARY KEY(source_text, start, end)
                );
                PRAGMA user_version=2;
                COMMIT;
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
        self.save_sense(entry.headword, sense)

    def save_sense(self, term: str, sense: Sense) -> None:
        with self.db:
            self._insert_sense(term, sense)

    def _insert_sense(self, term: str, sense: Sense) -> None:
        saved_at = datetime.now(timezone.utc).isoformat()
        inserted = self.db.execute("INSERT OR IGNORE INTO vocabulary VALUES(?,?,?,?,?,?)",
                                   (term, sense.id, sense.definition, sense.part_of_speech, sense.source, saved_at))
        if inserted.rowcount or is_withdrawn_learner_definition(sense.definition, sense.source):
            return
        if self._withdrawn(self._saved_sense(term, sense.id)):
            self.db.execute("""UPDATE vocabulary SET definition=?, part_of_speech=?, source=?, saved_at=?
                WHERE term=? AND sense_id=?""",
                            (sense.definition, sense.part_of_speech, sense.source, saved_at, term, sense.id))

    def save_reading_note(self, note: ReadingNote, vocabulary_sense: tuple[str, Sense] | None = None) -> None:
        if (not 0 <= note.start < note.end <= len(note.source_text)
                or not note.term.strip() or not note.definition.strip()):
            raise ValueError("Invalid reading note")
        with self.db:
            if vocabulary_sense is not None:
                self._insert_sense(*vocabulary_sense)
            self.db.execute("""INSERT INTO reading_notes VALUES(?,?,?,?,?,?)
                ON CONFLICT(source_text, start, end) DO UPDATE SET definition=excluded.definition,
                    source=excluded.source, saved_at=excluded.saved_at
                WHERE reading_notes.definition<>excluded.definition OR reading_notes.source<>excluded.source""",
                            (note.source_text, note.start, note.end, note.definition, note.source,
                             datetime.now(timezone.utc).isoformat()))

    def has_reading_note(self, note: ReadingNote) -> bool:
        return self.db.execute("""SELECT 1 FROM reading_notes
            WHERE source_text=? AND start=? AND end=? AND definition=? AND source=?""",
                               (note.source_text, note.start, note.end, note.definition, note.source)).fetchone() is not None

    def reading_notes(self) -> list[dict]:
        return [dict(row) for row in self.db.execute("""SELECT *, substr(source_text, start+1, end-start) AS term
            FROM reading_notes ORDER BY saved_at DESC, start DESC""")]

    def remove_reading_note(self, source_text: str, start: int, end: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM reading_notes WHERE source_text=? AND start=? AND end=?",
                            (source_text, start, end))

    def has_saved_sense(self, term: str, sense_id: str) -> bool:
        row = self._saved_sense(term, sense_id)
        return row is not None and not self._withdrawn(row)

    def _saved_sense(self, term: str, sense_id: str):
        return self.db.execute("SELECT definition, source FROM vocabulary WHERE term=? AND sense_id=?",
                               (term, sense_id)).fetchone()

    @staticmethod
    def _withdrawn(row):
        return row is not None and is_withdrawn_learner_definition(row["definition"] or "", row["source"] or "")

    def vocabulary(self) -> list[dict]:
        vocabulary = [dict(row) for row in self.db.execute("SELECT * FROM vocabulary ORDER BY saved_at DESC")]
        for row in vocabulary:
            if self._withdrawn(row):
                row["definition"] = "该学习义项已撤下，可重新查询。"
        return vocabulary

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
        payload = {"schema_version": 2, "vocabulary": self.vocabulary(), "reading_notes": self.reading_notes(),
                   "familiarity": [dict(r) for r in self.db.execute("SELECT * FROM familiarity")],
                   "profile": asdict(self.profile())}
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def delete_learning_data(self) -> None:
        with self.db:
            self.db.execute("DELETE FROM vocabulary")
            self.db.execute("DELETE FROM reading_notes")
            self.db.execute("DELETE FROM familiarity")
        self.db.execute("VACUUM")

    def close(self) -> None:
        self.db.close()

