import html
import re

from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QFrame

from lingolite.models import Entry, LookupResult, ReadingGuide, Sense
from lingolite.navigation import DefinitionTrail
from lingolite.panel import Popup
from lingolite.storage import UserStore


class Dictionary:
    def __init__(self):
        self.calls = []
        self.definitions = {"vanilla": "any of numerous climbing plants", "numerous": "amounting to a large number",
                            "plants": "a living organism", "number": "a mathematical concept", "alpha": "beta", "beta": "alpha"}

    def lookup(self, term):
        self.calls.append(term)
        key = term.casefold()
        value = self.definitions.get(key, "A definition.")
        return LookupResult(term, (Entry(key, "exact", (Sense(key, "n", value),)),))


def link_for(widget, term):
    for href, visible in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', widget.text()):
        if html.unescape(visible).casefold() == term.casefold():
            return html.unescape(href)
    raise AssertionError(f"No link for {term}")


def plain(widget):
    document = QTextDocument()
    document.setHtml(widget.text())
    return document.toPlainText()


def test_definition_can_be_explored_in_place_and_returned_without_losing_original(app, tmp_path):
    dictionary = Dictionary()
    store = UserStore(tmp_path / "user.sqlite3")
    panel = Popup(store, dictionary)
    source = "The term vanilla has several meanings."
    panel.set_result(LookupResult(source, kind="sentence", view="english", reading_guide=ReadingGuide()))
    frames = len(panel.findChildren(QFrame))
    requested = []
    panel.lookup_requested.connect(requested.append)
    panel.explain_expression(link_for(panel.definition, "vanilla"))
    assert plain(panel.gloss_definition) == dictionary.definitions["vanilla"]
    panel.explain_expression(link_for(panel.gloss_definition, "numerous"))
    assert panel.gloss_term.text() == "numerous" and len(panel.trail.pages) == 2
    assert plain(panel.definition) == source
    assert len(panel.findChildren(QFrame)) == frames and not requested
    panel.go_back()
    assert panel.gloss_term.text() == "vanilla"
    assert "background-color:" in panel.gloss_definition.text()
    panel.go_back()
    assert panel.inline_gloss.isHidden() and plain(panel.definition) == source
    assert panel._selected_span is None
    panel.dismiss()
    store.close()


def test_main_word_definition_and_online_explanation_are_both_clickable(app, tmp_path):
    dictionary = Dictionary()
    store = UserStore(tmp_path / "user.sqlite3")
    panel = Popup(store, dictionary)
    panel.set_result(dictionary.lookup("vanilla"))
    panel.explain_expression(link_for(panel.definition, "numerous"))
    assert panel.gloss_term.text() == "numerous"
    panel.set_result(LookupResult("A source sentence.", kind="sentence", view="english", english_explanation="There are numerous plants."))
    panel.explain_expression(link_for(panel.definition, "numerous"))
    assert panel.gloss_term.text() == "numerous" and len(panel.trail.pages) == 1
    assert "background-color:" in panel.definition.text()
    assert plain(panel.match) == "A source sentence."
    panel.dismiss()
    store.close()


def test_cycles_and_repeated_clicks_never_create_unbounded_history_or_queries():
    dictionary = Dictionary()
    trail = DefinitionTrail(dictionary)
    trail.open("alpha", trail.resolve("alpha"), root=True)
    for _ in range(100):
        trail.open("beta", trail.resolve("beta"))
        trail.open("alpha", trail.resolve("alpha"))
    assert len(trail.pages) == 1
    assert dictionary.calls == ["alpha", "beta"]
    for i in range(200):
        term = f"word{i}"
        trail.open(term, trail.resolve(term))
    assert len(trail.pages) == trail.MAX_HISTORY
    assert len(trail.cache) == trail.MAX_CACHE
    trail.clear()
    assert not trail.pages and not trail.cache


def test_old_definition_links_cannot_navigate_after_the_definition_was_replaced(app, tmp_path):
    dictionary = Dictionary()
    store = UserStore(tmp_path / "user.sqlite3")
    panel = Popup(store, dictionary)
    panel.set_result(LookupResult("vanilla", kind="sentence", view="english", reading_guide=ReadingGuide()))
    panel.explain_expression(link_for(panel.definition, "vanilla"))
    stale = link_for(panel.gloss_definition, "plants")
    panel.explain_expression(link_for(panel.gloss_definition, "numerous"))
    calls = len(dictionary.calls)
    panel.explain_expression(stale)
    assert panel.gloss_term.text() == "numerous" and len(dictionary.calls) == calls
    panel.dismiss()
    assert not panel.trail.cache and not panel.trail.pages and not panel._text_regions
    store.close()


def test_internal_navigation_emits_cancellation_without_external_lookup(app, tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    panel = Popup(store, Dictionary())
    panel.set_result(LookupResult("vanilla", kind="sentence", view="english", reading_guide=ReadingGuide()))
    events, lookups = [], []
    panel.internal_interaction.connect(lambda: events.append(True))
    panel.lookup_requested.connect(lookups.append)
    panel.explain_expression(link_for(panel.definition, "vanilla"))
    panel.explain_expression(link_for(panel.gloss_definition, "numerous"))
    panel.go_back()
    assert len(events) >= 3 and not lookups
    panel.dismiss()
    store.close()


def test_failed_nested_lookup_keeps_previous_page_and_can_retry(app, tmp_path):
    class UnavailableDictionary(Dictionary):
        unavailable = True

        def lookup(self, term):
            if self.unavailable and term == "numerous":
                raise OSError("dictionary unavailable")
            return super().lookup(term)

    dictionary = UnavailableDictionary()
    store = UserStore(tmp_path / "user.sqlite3")
    panel = Popup(store, dictionary)
    panel.set_result(LookupResult("vanilla", kind="sentence", view="english", reading_guide=ReadingGuide()))
    panel.explain_expression(link_for(panel.definition, "vanilla"))
    link = link_for(panel.gloss_definition, "numerous")
    panel.explain_expression(link)
    assert panel.gloss_term.text() == "vanilla" and len(panel.trail.pages) == 1
    assert not panel.status.isHidden()
    dictionary.unavailable = False
    panel.explain_expression(link)
    assert panel.gloss_term.text() == "numerous" and panel.status.isHidden()
    panel.dismiss()
    store.close()
