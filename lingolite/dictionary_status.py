"""Small readiness probes; dictionary pages stay on disk and are queried on demand."""
import json
from pathlib import Path
import sqlite3

from .dictionary import DATA_DIR


def bundled_status(directory=DATA_DIR):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    result = []
    for file, key, name in (("simple_english.sqlite3", "simple_english", "简明英英"),
                            ("wordnet.sqlite3", "wordnet", "WordNet 英英"),
                            ("bilingual.sqlite3", "bilingual", "ECDICT 英汉")):
        ready = False
        path = directory / file
        if path.is_file():
            try:
                with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as db:
                    ready = db.execute("SELECT 1 FROM entries LIMIT 1").fetchone() is not None
            except sqlite3.Error:
                pass
        result.append({"name": name, "ready": ready, "headwords": manifest.get(key, {}).get("headwords", 0)})
    return result


def multilingual_status(directory=DATA_DIR):
    from .languages import language_name
    path = Path(directory) / "multilingual-manifest.json"
    if not path.is_file():
        return "中日德英扩展词库尚未安装。"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    counts = manifest.get("headwords", {})
    return "WikDict 中日德英 · " + ("已就绪" if (Path(directory) / "multilingual.sqlite3").is_file() else "文件缺失") + "\n" + "\n".join(
        language_name(code) + "原语言释义 " + f"{counts.get(code+'-'+code, 0):,}" + " 词条 · 双语 " +
        f"{sum(n for pair,n in counts.items() if pair.startswith(code+'-') and pair != code+'-'+code):,}" + "（含不同方向重叠）"
        for code in ("zh", "ja", "de", "en"))
