"""User-triggered offline checks for a copied EXE. Never inspects selected text."""
from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
import traceback
from pathlib import Path

from . import __version__
from .paths import application_directory


def run(report_path: Path) -> int:
    report_path = Path(report_path).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    english_trial = (application_directory() / "english-trial.flag").is_file()
    result = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)),
              "edition": "english-trial" if english_trial else "full",
              "platform": platform.platform(), "python_runtime": platform.python_version(),
              "checks": {}, "module_paths": {}, "success": False}

    def check(name, function):
        started = time.perf_counter()
        try:
            details = function()
            result["checks"][name] = {"ok": True, "details": details,
                "elapsed_ms": round((time.perf_counter()-started)*1000, 2)}
        except Exception:
            result["checks"][name] = {"ok": False, "error": traceback.format_exc()}

    from .dictionary import OfflineDictionary
    from .sentences import LookupService
    service = LookupService()

    def word():
        value = service.lookup("curious")
        assert value.entries and value.entries[0].senses[0].definition
        of = service.lookup("of").entries[0]
        assert of.senses[0].part_of_speech == "prep" and "Simple English Wiktionary" in of.senses[0].source
        assert service.lookup("he").entries[0].senses[0].part_of_speech == "pron"
        texted = service.lookup("texted").entries[0]
        assert texted.headword == "text" and texted.senses[0].part_of_speech == "v"
        assert any("众多" in meaning or "许多" in meaning for meaning in service.dictionary.hints("numerous"))
        return "WordNet and learner dictionary available: of/preposition, he/pronoun, texted → text"

    def inflection():
        assert any(entry.headword == "go" for entry in service.lookup("went").entries)
        assert service.lookup("take off").entries[0].headword == "take off"
        return "went → go; take off"

    def translation():
        value = service.lookup("Although it was raining, she went for a walk.")
        assert value.translation, value.message
        assert "雨" in value.translation and "散步" in value.translation
        return value.translation

    def grammar():
        value = service.lookup("Although it was raining, she went for a walk.", sentence_view="english")
        assert value.reading_guide and value.view == "english"
        assert not value.reading_guide.clauses
        assert service.dictionary.lookup("raining").entries
        return "Continuous English reading and on-demand offline definitions available"

    check("english_dictionary", word)
    def pronunciation():
        dictionary = service.dictionary
        apple = dictionary.lookup("apple").entries[0]
        texted = dictionary.lookup("texted").entries[0]
        assert apple.pronunciation == "ˈæpl"
        assert texted.headword == "text" and texted.pronunciation == "tekst"
        return "Offline phonetics available for words and restored headwords"
    check("offline_pronunciation", pronunciation)
    def multilingual():
        from .local_dictionary import LocalDictionary
        from .dictionary import DATA_DIR
        dictionary = LocalDictionary(DATA_DIR)
        pairs = []
        for source, term in (("zh", "语言"), ("ja", "言語"), ("de", "Sprache"), ("en", "language")):
            for target in ("zh", "ja", "de", "en"):
                value = dictionary.lookup_languages(term, source, target)
                assert value.entries, source + "→" + target + ": " + value.message
                pairs.append(source + "→" + target)
        return pairs
    def english_trial_dictionaries():
        from .local_dictionary import LocalDictionary

        dictionary = LocalDictionary(report_path.parent)
        english = dictionary.lookup_languages("apple", "en", "en")
        chinese = dictionary.lookup_languages("apple", "en", "zh")
        assert english.entries and english.entries[0].senses
        assert any("苹果" in sense.definition for entry in chinese.entries for sense in entry.senses)
        return "English definitions and English-to-Chinese ECDICT available"

    if english_trial:
        check("english_trial_dictionaries", english_trial_dictionaries)
    else:
        check("multilingual_dictionaries", multilingual)
    check("inflection_and_phrase", inflection)
    check("offline_sentence_translation", translation)
    check("english_reading_guide", grammar)

    def local_import():
        from .dictionary import DATA_DIR
        from .local_dictionary import import_dictionary, LocalDictionary
        with tempfile.TemporaryDirectory(prefix="dictionary-check-", dir=report_path.parent) as temporary:
            info = import_dictionary(DATA_DIR / "import-selfcheck.mdx", Path(temporary), title="Public self-check sample")
            dictionary = LocalDictionary(Path(temporary), [info])
            entry = dictionary.lookup("selfcheck").entries[0]
            assert entry.senses[0].definition == "An original public dictionary test entry."
            assert "Public self-check sample" in entry.senses[0].source
            return "MDX 2.x indexing, redirect and local dictionary priority available"
    check("offline_dictionary_import", local_import)

    def idle_release():
        translator = service.translator
        assert translator.release_if_idle(now=translator.last_used + 181)
        assert not translator._loaded
        assert "雨" in translator.translate("Although it was raining, she went for a walk.", "zh")
        return "Idle sentence model can be unloaded and loaded again"
    check("idle_model_release_and_reload", idle_release)

    def logon_command():
        from .autostart import startup_command
        command = startup_command(report_path.parent)
        assert "--autostart" in command and "--data-dir" in command
        return "Quoted logon command available; self-check did not register startup"
    check("logon_startup_command", logon_command)

    def ui():
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication
        from .panel import Popup
        from .storage import UserStore
        from .theme import apply_theme
        app = QApplication.instance() or QApplication(["LingoLite self-check"])
        app.setFont(QFont("Segoe UI", 10))
        apply_theme(app, "light")
        with tempfile.TemporaryDirectory(prefix="lingolite-check-", dir=report_path.parent) as temporary:
            store = UserStore(Path(temporary) / "test.sqlite3")
            panel = Popup(store)
            panel.set_result(service.lookup("curious"))
            panel.show()
            app.processEvents()
            panel.resize_to_content()
            app.processEvents()
            assert panel.grab().save(str(report_path.with_suffix(".png")))
            details = {"width": panel.width(), "height": panel.height(), "material": panel._material}
            panel.hide()
            panel.deleteLater()
            store.close()
        return details

    def accessibility():
        import comtypes.client
        from .windows import _uia_types
        module = _uia_types(comtypes.client)
        automation = comtypes.client.CreateObject(module.CUIAutomation, interface=module.IUIAutomation)
        assert automation
        automation = None
        return "Windows UI Automation initialized without reading any window"

    def hooks():
        from .selection import SelectionMonitor
        monitor = SelectionMonitor()
        try:
            monitor.start()
            assert monitor.mouse_hook and monitor.accessibility_hook
            return "Native mouse / text-selection hooks registered"
        finally:
            monitor.stop()

    check("qt_window_and_screenshot", ui)
    check("windows_accessibility", accessibility)
    check("native_selection_hooks", hooks)
    for name in ("PySide6", "ctranslate2", "sentencepiece", "spacy", "en_core_web_sm"):
        module = sys.modules.get(name)
        result["module_paths"][name] = str(getattr(module, "__file__", "not loaded"))
    result["success"] = all(item["ok"] for item in result["checks"].values())
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["success"] else 1

