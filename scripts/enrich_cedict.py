"""Retain the existing CC-CEDICT data in its direct Chinese→English direction."""
from pathlib import Path
import gzip
import hashlib
import re

from lingolite.dictionary import normalize

ROOT = Path(__file__).resolve().parents[1]


def enrich(db):
    path = ROOT / "data/cedict.txt.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            match = re.match(r"^(\S+) (\S+) \[([^]]+)\] /(.+)/\s*$", line)
            if not match:
                continue
            traditional, simplified, pronunciation, gloss = match.groups()
            for word in dict.fromkeys((traditional, simplified)):
                term = normalize(word)
                definition = "; ".join(gloss.split("/"))
                db.execute("""INSERT INTO senses(language,definition_language,term,display,pos,definition,rank,source,examples)
                    SELECT 'zh','en',?,?,?, ?,0,'cedict','[]' WHERE NOT EXISTS
                    (SELECT 1 FROM senses WHERE language='zh' AND definition_language='en' AND term=? AND definition=?)""",
                    (term, word, "", definition, term, definition))
                db.execute("INSERT OR IGNORE INTO metadata VALUES('zh',?,?,?)", (term, pronunciation, ""))
    db.commit()
    with path.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    print("Indexed direct CC-CEDICT Chinese-English", flush=True)
    return {path.name: {"url": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz", "sha256": checksum,
                       "license": "CC BY-SA 4.0", "snapshot": "2026-11-10"}}
