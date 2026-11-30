import sqlite3
import pytest
from PySide6.QtGui import QTextDocument
from lingolite.local_dictionary import import_dictionary, LocalDictionary
from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.sentences import DictionaryReadingGuide, translation_warning
from lingolite.storage import UserStore
from dictionary_fixtures import mdx, stardict


@pytest.mark.parametrize("writer,suffix", [(mdx, ".mdx"), (stardict, ".ifo")])
def test_real_import_formats_local_priority_redirects_and_no_html_execution(tmp_path, writer, suffix):
    source = writer(tmp_path / ("sample" + suffix), {"walk": '<p>Move on foot.</p><script>bad()</script><img src="https://invalid.local/a">',
                "walked": "@@@LINK=walk", "cyclea": "@@@LINK=cycleb", "cycleb": "@@@LINK=cyclea", "give up": "Stop trying."})
    directory = tmp_path / "dictionaries"
    info = import_dictionary(source, directory, title="My local dictionary")
    dictionary = LocalDictionary(directory, [info])
    for word in ("walk", "walked"):
        result = dictionary.lookup(word)
        assert result.entries[0].headword == "walk"
        assert result.entries[0].senses[0].definition == "Move on foot."
        assert "My local dictionary" in result.entries[0].senses[0].source
    assert dictionary.lookup("curious").entries  # Built-in fallback stays available.
    assert not dictionary._local("cyclea", "english")
    assert "give up" in dictionary.exact_terms(["give up"])
    assert any(item.term == "give up" for item in DictionaryReadingGuide(dictionary).read("Please give up the plan.").expressions)
    info["enabled"] = False
    dictionary.config = (info,)
    assert "My local dictionary" not in dictionary.lookup("walk").entries[0].senses[0].source


def test_failed_import_is_atomic_and_stardict_missing_parts_is_clear(tmp_path):
    file = tmp_path / "broken.ifo"
    file.write_text("StarDict's dict ifo file\nsametypesequence=h\nwordcount=1\n", encoding="utf-8")
    destination = tmp_path / "dictionaries"
    with pytest.raises(FileNotFoundError):
        import_dictionary(file, destination)
    assert not list(destination.glob("*"))


def test_recursive_chinese_is_current_word_and_back_restores_definition_and_hints(app, tmp_path):
    en = mdx(tmp_path / "english.mdx", {"vanilla": "A numerous example.", "numerous": "Existing in large numbers."})
    zh = stardict(tmp_path / "chinese.ifo", {"vanilla": "香草；原味的", "numerous": "众多的；许多的"}, html=False)
    directory = tmp_path / "dictionaries"
    english = import_dictionary(en, directory)
    chinese = import_dictionary(zh, directory, kind="chinese")
    dictionary = LocalDictionary(directory, [english, chinese])
    store = UserStore(tmp_path / "user.sqlite3")
    store.set("chinese_assistance", True)
    panel = Popup(store, dictionary)
    panel.set_result(LookupResult("vanilla", kind="sentence", view="english", reading_guide=ReadingGuide()))
    panel.explain_expression("word:vanilla#0")
    assert "香草" in panel.gloss_hint.text() and not panel.gloss_hint.isHidden()
    import html,re
    link = next(html.unescape(href) for href in re.findall(r'href="([^"]+)"', panel.gloss_definition.text()) if ":numerous#" in href)
    panel.explain_expression(link)
    assert "众多" in panel.gloss_hint.text() and "香草" not in panel.gloss_hint.text()
    panel.go_back()
    assert "香草" in panel.gloss_hint.text()
    panel.gloss_chinese.setChecked(False)
    assert panel.gloss_hint.isHidden() and not store.get("chinese_assistance")
    panel.gloss_chinese.setChecked(True)
    assert not panel.gloss_hint.isHidden() and store.get("chinese_assistance")
    panel.dismiss();store.close()


def test_builtin_bilingual_and_part_of_speech_selection():
    dictionary = LocalDictionary(".tmp/no-imported-dictionaries")
    assert any("众多" in meaning or "许多" in meaning for meaning in dictionary.hints("numerous"))
    assert any("香草" in meaning for meaning in dictionary.hints("vanilla"))
    assert all(line.startswith(("v.", "vt.", "vi.")) for line in dictionary.hints("charge", "v"))
    assert dictionary.lookup("curious").entries[0].senses[0].source.startswith("Simple English")


def test_numeric_guard_preserves_valid_translation_and_flags_missing_quantities():
    assert not translation_warning("The fan draws 300 mA.", "风扇耗电 300 毫安。")
    assert "300" in translation_warning("The fan draws 300 mA.", "风扇正常工作。")
    assert not translation_warning("A useful example.", "一个有用的例子。")


def test_stardict_aliases_and_regular_inflections_in_imported_dictionary(tmp_path):
    file = stardict(tmp_path / "custom.ifo", {"glarp": "An original fixture verb, not a real dictionary entry."})
    file.with_suffix(".syn").write_bytes(b"glarped\0\0\0\0\0")
    directory = tmp_path / "dictionaries"
    info = import_dictionary(file, directory)
    dictionary = LocalDictionary(directory, [info])
    assert dictionary.lookup("glarped").entries[0].headword == "glarp"
    assert dictionary.lookup("glarping").entries[0].headword == "glarp"


def test_gloss_sense_choice_survives_back_navigation(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    panel = Popup(store)
    panel.set_result(LookupResult("bank", kind="sentence", view="english", reading_guide=ReadingGuide()))
    panel.explain_expression("word:bank#0")
    assert len(panel.trail.current.entry.senses) > 1
    panel.next_gloss_sense()
    previous = panel.trail.current.definition
    import html,re
    href = html.unescape(re.search(r'href="([^"]+)"', panel.gloss_definition.text()).group(1))
    panel.explain_expression(href)
    panel.go_back()
    assert panel.trail.current.sense_index == 1 and panel.trail.current.definition == previous
    panel.dismiss();store.close()


def test_settings_import_finishes_on_worker_and_enables_local_dictionary(app, tmp_path, monkeypatch):
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QFileDialog
    from lingolite.dictionary_dialog import DictionaryDialog
    file = mdx(tmp_path / "sample.mdx", {"sample": "An original public sample."})
    store = UserStore(tmp_path / "user.sqlite3")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(file), ""))
    dialog = DictionaryDialog(store)
    dialog.choose("english")
    for _ in range(100):
        QTest.qWait(10)
        if not dialog.job.isRunning() and store.get("local_dictionaries"):
            break
    assert store.get("local_dictionaries")[0]["entries"] == 1
    assert dialog.list.count() == 1
    dialog.disable()  # No selection must not change the imported entry.
    dialog.accept();dialog.deleteLater();store.close()


def test_mdx_multi_block_chinese_and_partial_file_is_not_installed(tmp_path):
    file = mdx(tmp_path / "chinese.mdx", {"alpha": "<p>这是一个跨越多个压缩块的中文词条。</p>", "beta": "第二个词条"}, chunk_size=7)
    destination = tmp_path / "dictionaries"
    info = import_dictionary(file, destination, kind="chinese")
    dictionary = LocalDictionary(destination, [info])
    assert "跨越多个压缩块" in dictionary.hints("alpha")[0]
    existing = list(destination.glob("*.sqlite3"))
    file.write_bytes(file.read_bytes()[:-5])
    with pytest.raises(ValueError):
        import_dictionary(file, destination)
    assert list(destination.glob("*.sqlite3")) == existing and not list(destination.glob("*.pending"))
