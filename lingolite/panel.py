from __future__ import annotations
from html import escape
import re
import hashlib
import sqlite3
from urllib.parse import quote, unquote

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QKeySequence, QPainter, QPainterPath, QShortcut, QTextDocument
from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QHBoxLayout, QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .glass import apply_backdrop
from .brand import NAME_EN
from .learning import ResultComposer
from .models import LookupResult
from .navigation import DefinitionTrail, dictionary_editions
from .storage import ReadingNote, UserStore
from .theme import PANEL_RADIUS, PANEL_WIDTH, POS, inline_selection_icon, label
from .languages import BADGES, LEARNING_VIEWS, MAX_LOOKUP_LENGTH, language_name, selection_language

MIN_PANEL_WIDTH = 250
MAX_PANEL_WIDTH = 600
POPUP_LAYOUT_SIZE_KEY = "popup_layout_size"
RESIZE_MARGIN = 7
MOUSE_WORD_LINKS = Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse
SAVE_ERROR_MESSAGE = "保存失败，请检查用户数据目录。"


def clamped_position(x, y, width, height, left, top, screen_width, screen_height):
    return (max(left, min(x, left + screen_width - width)),
            max(top, min(y, top + screen_height - height)))


class Popup(QFrame):
    lookup_requested = Signal(str)
    settings_requested = Signal()
    vocabulary_requested = Signal()
    sentence_view_requested = Signal(str)
    fragment_requested = Signal(int, int)
    dismissed = Signal()
    internal_interaction = Signal()

    def __init__(self, store: UserStore, dictionary=None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.store = store
        self.result = LookupResult("")
        self._editions = ()
        self.presentation = None
        self.entry_index = self.sense_index = 0
        self.interactive = False
        self._changing = False
        self._material = "transparent"
        self._material_theme = None
        self._anchor = None
        saved_size = store.get(POPUP_LAYOUT_SIZE_KEY, {})
        self._manual_size = {
            axis: saved_size[axis]
            for axis in ("width", "height")
            if isinstance(saved_size, dict) and type(saved_size.get(axis)) is int and saved_size[axis] > 0
        }
        self._resize_drag = None
        self._selected_span = None
        self._source_link_return = None
        self._text_regions = {}
        self._region_selections = {}
        if dictionary is None:
            from .local_dictionary import LocalDictionary
            dictionary = LocalDictionary(store.path.parent / "dictionaries", store.get("local_dictionaries", []),
                                         learner_first=store.get("learner_first", True),
                                         primary_sources=store.get("dictionary_primary", {}))
        self.trail = DefinitionTrail(dictionary)
        self.setObjectName("popup")
        self.setWindowTitle(NAME_EN)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumWidth(MIN_PANEL_WIDTH)
        self.setMouseTracking(True)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(14, 8, 14, 9)
        self.outer.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(5)
        self.header_mark = label(wrap=False)
        self.header_mark.setFixedSize(19, 22)
        self.header_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.header_mark.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.update_header_mark()
        header.addWidget(self.header_mark, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.word = label(name="word", wrap=False)
        self.word.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.word.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.set_heading(NAME_EN)
        header.addWidget(self.word, 1, Qt.AlignmentFlag.AlignVCenter)
        self.save = self.tool("＋", "保存当前义项 · Ctrl+S", self.save_current)
        header.addWidget(self.save)
        self.menu_button = self.tool("···", "更多选项", self.open_menu)
        header.addWidget(self.menu_button)
        header.addWidget(self.tool("×", "关闭浮窗", self.dismiss))
        self.outer.addLayout(header)

        self.search_bar = QWidget()
        self.search_bar.setObjectName("searchBar")
        search_stack = QVBoxLayout(self.search_bar)
        search_stack.setContentsMargins(0, 0, 0, 0)
        search_stack.setSpacing(4)
        search_layout = QHBoxLayout()
        search_layout.setContentsMargins(0, 0, 0, 0)
        search_layout.setSpacing(4)
        self.search = QLineEdit()
        self.search.setPlaceholderText("单词、短语或句子…")
        self.search.returnPressed.connect(self.submit)
        search_layout.addWidget(self.search)
        self.go = self.tool("↵", "查词", self.submit)
        search_layout.addWidget(self.go)
        search_stack.addLayout(search_layout)
        self.search_error = label(f"输入超过 {MAX_LOOKUP_LENGTH} 字。请缩短后再查询。", "muted")
        self.search_error.hide()
        search_stack.addWidget(self.search_error)
        self.search.textChanged.connect(self.update_search_error)
        self.outer.addWidget(self.search_bar)

        self.sentence_switch = QWidget()
        self.sentence_switch.setObjectName("sentenceSwitch")
        switch = QHBoxLayout(self.sentence_switch)
        switch.setContentsMargins(0, 0, 0, 0)
        switch.setSpacing(2)
        self.native_view = QPushButton("母语译文")
        self.english_view = QPushButton("英文解释")
        self._reading_view = None
        for button, mode in ((self.english_view, "english"), (self.native_view, "native")):
            button.setObjectName("view")
            button.setFixedHeight(26)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, mode=mode: self.request_sentence_view(mode))
            switch.addWidget(button)
        switch.addStretch()
        header.insertWidget(2, self.sentence_switch, 1)

        self.scroll = QScrollArea()
        self.scroll.setFixedHeight(22)
        self.scroll.setObjectName("readingScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.content.setObjectName("readingContent")
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(0, 0, 2, 0)
        self.body.setSpacing(4)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.pronunciation = label("", "pronunciation")
        self.body.addWidget(self.pronunciation)
        self.match = label("", "caption")
        self.body.addWidget(self.match)
        self.entry_combo = QComboBox()
        self.entry_combo.currentIndexChanged.connect(self.change_entry)
        self.body.addWidget(self.entry_combo)
        self.sense_combo = QComboBox()
        self.sense_combo.currentIndexChanged.connect(self.change_sense)
        self.body.addWidget(self.sense_combo)
        self.definition = label("划选中文、日语、德语或英语，松开鼠标即可查看。", "definition")
        for widget in (self.match, self.definition):
            self.enable_word_links(widget)
        self.body.addWidget(self.definition)
        self.structure_notice = label("", "muted")
        self.body.addWidget(self.structure_notice)
        self.definition.installEventFilter(self)
        self.match.installEventFilter(self)
        self._phrase_press = None
        self.fragment_text = label("", "hint")
        self.fragment_text.setTextFormat(Qt.TextFormat.PlainText)
        self.body.addWidget(self.fragment_text)
        self.example = label("", "example")
        self.enable_word_links(self.example)
        self.body.addWidget(self.example)
        self.hint = label("", "hint")
        self.body.addWidget(self.hint)
        self.more_text = label("", "muted")
        self.body.addWidget(self.more_text)
        self.source_combo = QComboBox()
        self.source_combo.setAccessibleName("查看其他词典")
        self.source_combo.currentIndexChanged.connect(self.change_source)
        self.body.addWidget(self.source_combo)
        self.inline_gloss = QFrame()
        self.inline_gloss.setObjectName("inlineGloss")
        gloss = QVBoxLayout(self.inline_gloss)
        gloss.setContentsMargins(9, 5, 9, 7)
        gloss.setSpacing(2)
        gloss_header = QHBoxLayout()
        self.gloss_back = self.tool("‹", "返回上一层 · Alt+Left", self.go_back)
        gloss_header.addWidget(self.gloss_back)
        self.gloss_term = label("", "glossTerm")
        gloss_header.addWidget(self.gloss_term, 1)
        self.gloss_context = self.tool("?", "为什么推荐这个词义？", checkable=True)
        self.gloss_context.hide()
        gloss_header.addWidget(self.gloss_context)
        self.gloss_sense = self.tool("›", "切换其他词义", self.next_gloss_sense)
        gloss_header.addWidget(self.gloss_sense)
        self.gloss_save = self.tool("＋", "保存当前义项 · Ctrl+S", self.save_current)
        gloss_header.addWidget(self.gloss_save)
        self.gloss_chinese = self.tool("中", "显示当前词的中文 · Ctrl+H", checkable=True)
        gloss_header.addWidget(self.gloss_chinese)
        gloss_header.addWidget(self.tool("×", "收起词义", self.hide_gloss))
        gloss.addLayout(gloss_header)
        self.gloss_pronunciation = label("", "pronunciation")
        gloss.addWidget(self.gloss_pronunciation)
        self.gloss_definition = label("", "glossDefinition")
        self.enable_word_links(self.gloss_definition)
        gloss.addWidget(self.gloss_definition)
        self.gloss_hint = label("", "hint")
        gloss.addWidget(self.gloss_hint)
        self.gloss_reason = label("", "hint")
        self.gloss_reason.setTextFormat(Qt.TextFormat.PlainText)
        self.gloss_reason.setVisible(False)
        self.gloss_context.toggled.connect(lambda _: (self.render_gloss(), self.resize_to_content()))
        gloss.addWidget(self.gloss_reason)
        self.gloss_source_combo = QComboBox()
        self.gloss_source_combo.setAccessibleName("切换当前词的词典")
        self.gloss_source_combo.currentIndexChanged.connect(self.change_gloss_source)
        gloss.addWidget(self.gloss_source_combo)
        self.body.addWidget(self.inline_gloss)
        self.scroll.setWidget(self.content)
        self.outer.addWidget(self.scroll)
        self.status = label("", "muted")
        self.outer.addWidget(self.status)

        self.footer = QWidget()
        self.footer.setObjectName("footerControls")
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(3)
        self.source = label("WordNet · offline", "source", False)
        footer.addWidget(self.source, 1)
        self.chinese = self.tool("中", "按需查看中文辅助 · Ctrl+H", checkable=True)
        self.chinese.toggled.connect(self.toggle_chinese)
        self.gloss_chinese.toggled.connect(self.chinese.setChecked)
        footer.addWidget(self.chinese)
        self.previous = self.tool("‹", "上一个义项", lambda: self.step_sense(-1))
        self.next = self.tool("›", "下一个义项", lambda: self.step_sense(1))
        footer.addWidget(self.previous)
        footer.addWidget(self.next)
        self.outer.addWidget(self.footer)
        # Kept as state controls for keyboard shortcuts and component tests; hidden from the compact default.
        self.more = QPushButton(self)
        self.more.setCheckable(True)
        self.more.hide()
        self.more.toggled.connect(self.render_more)
        self.pin = QPushButton(self)
        self.pin.setCheckable(True)
        self.pin.hide()
        self.shortcuts = []
        for key, callback in (("Escape", self.dismiss), ("Ctrl+S", self.save_current),
                              ("Ctrl+H", self.chinese.toggle), ("Ctrl+L", lambda: self.show_input(True)),
                              ("Alt+Right", lambda: self.step_sense(1)), ("Alt+Left", self.go_back),
                              ("Ctrl+Return", self.request_fragment)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        self.search_bar.hide()
        self.chinese.setChecked(store.get("chinese_assistance", store.profile().explanation_level <= 1))
        self.set_empty()

    def tool(self, text, tooltip, callback=None, checkable=False):
        button = QPushButton(text)
        button.setObjectName("tool")
        button.setFixedSize(24, 24)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.setCheckable(checkable)
        if callback:
            button.clicked.connect(callback)
        return button

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        # Windows layered windows pass clicks through pixels with zero alpha.
        # Keep the resize corners hit-testable without painting a visible frame.
        painter.fillRect(rect.adjusted(2, 2, -2, -2), QColor(0, 0, 0, 1))
        path = QPainterPath()
        path.addRoundedRect(rect, PANEL_RADIUS, PANEL_RADIUS)
        dark = bool(QApplication.instance().property("lingolite_dark"))
        transparency = QApplication.instance().property("lingolite_transparency")
        color = QColor("#111d30" if dark else "#f7faff")
        color.setAlpha(255 - round((35 if transparency is None else transparency) * 0.24))
        painter.fillPath(path, color)
        painter.setPen(QColor(200, 210, 228, 95) if dark else QColor(78, 96, 127, 105))
        for offset in (8, 12):
            x, y = self.width() - 6, self.height() - 6
            painter.drawLine(x - offset, y + 2, x + 2, y - offset)

    def showEvent(self, event):
        super().showEvent(event)
        dark = bool(QApplication.instance().property("lingolite_dark"))
        transparency = QApplication.instance().property("lingolite_transparency") or 35
        if QApplication.platformName() != "offscreen" and self._material_theme != (dark, transparency):
            self.clearMask()
            self._material = apply_backdrop(int(self.winId()), dark, transparency)
            self._material_theme = (dark, transparency)
            self.update()

    def set_empty(self):
        self.structure_preview = False
        self._fragment_pending = False
        self._fragment_note = None
        self._source_note_page = None
        self._phrase_press = None
        self._selected_span = None
        self._source_link_return = None
        for widget in (self.match, self.definition):
            widget.setTextInteractionFlags(MOUSE_WORD_LINKS)
            widget.setAccessibleDescription("")
            widget.setToolTip("")
        self._text_regions.clear()
        self._region_selections.clear()
        self.trail.clear()
        self.word.show()
        self.match.setTextFormat(Qt.TextFormat.PlainText)
        self.match.setStyleSheet("")
        for widget in (self.entry_combo, self.sense_combo, self.pronunciation, self.match, self.example, self.hint,
                       self.more_text, self.source_combo, self.status, self.sentence_switch, self.inline_gloss, self.footer,
                       self.fragment_text, self.structure_notice):
            widget.hide()
        for button in (self.chinese, self.previous, self.next):
            button.setEnabled(False)
            button.hide()
        self.presentation = None
        self.refresh_save_actions()
        self.update_language_controls()
        self.english_view.setToolTip("")
        self.resize_to_content()

    def submit(self):
        text = self.search.text()
        if len(text) <= MAX_LOOKUP_LENGTH:
            self.lookup_requested.emit(text)

    def update_search_error(self, text):
        too_long = len(text) > MAX_LOOKUP_LENGTH
        self.go.setEnabled(not too_long)
        if self.search_error.isHidden() == too_long:
            self.search_error.setVisible(too_long)
            self.resize_to_content()

    def show_input(self, visible=True):
        self.search_bar.setVisible(visible)
        if visible:
            self.interactive = True
            self.activateWindow()
            self.search.setFocus()
            self.search.selectAll()
        self.resize_to_content()

    def loading(self, text, view=None):
        self.search.setText(text)
        if view and self.result.kind == "sentence" and text.strip() == self.result.source_text:
            self.structure_preview = view == "structure" and self.result.view == "structure" and not self.result.reading_guide
            self._fragment_pending = False
            self.check_sentence_view(self.result.view)
            return
        self._reading_view = None
        self.set_empty()
        self.set_heading(text)
        self.definition.setText("…")
        self.definition.setTextFormat(Qt.TextFormat.PlainText)
        self.definition.setStyleSheet("")
        self.source.setText("正在查询…")
        word_count = len(text.split())
        sentence_like = word_count >= 3 or (word_count == 2 and text.rstrip().endswith((".", "!", "?")))
        if view == "structure" and sentence_like and len(text.strip()) <= MAX_LOOKUP_LENGTH:
            profile = self.store.profile()
            source = selection_language(text, profile.target_language, profile.native_language)
            self.result = LookupResult(text.strip(), source_language=source, target_language=source,
                                       kind="sentence", view="structure")
            self.structure_preview = True
            self.set_linked_text(self.definition, "source", self.result.source_text)
            self.word.hide()
            self.sentence_switch.show()
            self.check_sentence_view("structure")
        elif view in {"native", "english", "learning"}:
            self.word.hide()
            self.sentence_switch.show()
            self.check_sentence_view(None)
        self.resize_to_content()

    def set_result(self, result: LookupResult):
        if (self.structure_preview and result.kind == "sentence" and result.view == "structure" and
                result.reading_guide and result.source_text == self.result.source_text):
            self.structure_preview = False
            self.result = result
            self.render_sentence(update_source=self._phrase_press is None)
            return
        self._editions = dictionary_editions(result) if result.entries else ()
        self.fill_sources(self.source_combo, [book.source_provider for book in self._editions], 0)
        self.display_result(result)

    @staticmethod
    def fill_sources(combo, titles, index):
        combo.blockSignals(True)
        combo.clear()
        for title in titles:
            combo.addItem(title)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)
        combo.hide()
        combo.setToolTip("查看其他词典 · 切换仅影响当前词")

    def change_source(self, index):
        if 0 <= index < len(self._editions):
            self.internal_interaction.emit()
            self.display_result(self._editions[index])

    def display_result(self, result):
        self.result = result
        self.entry_index = self.sense_index = 0
        self.more.setChecked(False)
        self.set_empty()
        if result.kind == "sentence":
            self.render_sentence()
            return
        self._changing = True
        self.entry_combo.clear()
        for entry in result.entries:
            self.entry_combo.addItem(entry.headword + (" · 原词" if entry.match == "exact" else " · 还原"))
        self._changing = False
        if not result.entries:
            self.set_heading("未收录" if result.source_text.strip() else NAME_EN)
            self.definition.setText(result.message)
            self.definition.setTextFormat(Qt.TextFormat.PlainText)
            self.definition.setStyleSheet("")
            self.source.setText(result.source_provider)
            self.resize_to_content()
            return
        self.chinese.setEnabled(True)
        self.change_entry(0)
        if result.message:
            self.status.setText(result.message)
            self.status.show()
            self.resize_to_content()

    def change_entry(self, index):
        if self._changing or index < 0 or not self.result.entries:
            return
        self.entry_index = index
        entry = self.result.entries[index]
        self._changing = True
        self.sense_combo.clear()
        for i, sense in enumerate(entry.senses):
            self.sense_combo.addItem(f"{POS.get(sense.part_of_speech, sense.part_of_speech)} · {i+1} / {len(entry.senses)}")
        self._changing = False
        self.change_sense(0)

    def change_sense(self, index):
        if self._changing or index < 0 or not self.result.entries:
            return
        self.sense_index = index
        self.trail.clear()
        self.inline_gloss.hide()
        self._selected_span = None
        self._region_selections.clear()
        self._text_regions.clear()
        entry = self.result.entries[self.entry_index]
        self.presentation = ResultComposer().compose(self.result, self.store.profile(), self.entry_index,
                                                     index, self.store.feedback(entry.headword))
        view = self.presentation
        if not view:
            return
        self.set_heading(entry.headword)
        self.word.setToolTip(entry.headword)
        self.set_linked_text(self.definition, "definition", view.primary.definition)
        self.show_pronunciation(self.pronunciation, entry.pronunciation, self.result.source_language, entry.headword)
        details = entry.grammar
        self.match.setText(details)
        self.match.setVisible(bool(details))
        self.definition.setStyleSheet("")
        for button in (self.chinese, self.previous, self.next):
            button.show()
        self.footer.show()
        example = view.example or ""
        self.set_linked_text(self.example, "example", "“" + (example[:145] + "…" if len(example) > 145 else example) + "”" if example else "")
        self.example.setToolTip(example)
        self.example.setVisible(bool(example))
        morphology = self.result.source_text.strip() + " → " + entry.headword + " · " if entry.match == "inflection" else ""
        origin = self.result.source_provider if self.result.source_id else view.primary.source.removeprefix("本地词典 · ")
        short = morphology + origin + f" · {POS.get(view.primary.part_of_speech, '')} · {index+1}/{len(entry.senses)}"
        self.source.setText(self.source.fontMetrics().elidedText(short, Qt.TextElideMode.ElideRight, 196))
        self.source.setToolTip(morphology + view.primary.source + " · " + ("精确匹配" if entry.match == "exact" else "词形还原"))
        self.previous.setEnabled(index > 0)
        self.next.setEnabled(index + 1 < len(entry.senses))
        self.chinese.setChecked(self.store.get("chinese_assistance", view.show_native))
        self.refresh_save_actions()
        self.render_hint()
        self.render_more()

    def step_sense(self, direction):
        if self.presentation:
            target = max(0, min(len(self.presentation.entry.senses)-1, self.sense_index+direction))
            self.sense_combo.setCurrentIndex(target)

    def render_hint(self, *_):
        if not self.presentation:
            return
        entry = self.presentation.entry
        hints = self.native_hints(entry.headword, self.result.source_language, self.presentation.primary.part_of_speech, entry.chinese_hints)
        text = "\n".join(hints) or "此词暂无" + language_name(self.store.profile().native_language) + "释义。"
        self.hint.setText(text)
        self.hint.setToolTip("离线母语词义参考；可能包含多个意思，请结合语境选择。")
        self.hint.setVisible(self.chinese.isChecked())
        self.resize_to_content()

    def toggle_chinese(self, enabled):
        self.store.set("chinese_assistance", enabled)
        self.gloss_chinese.blockSignals(True)
        self.gloss_chinese.setChecked(enabled)
        self.gloss_chinese.blockSignals(False)
        self.render_hint()
        self.render_gloss()
        self.resize_to_content()

    def render_more(self, *_):
        if self.result.kind == "sentence":
            self.more_text.setText(self.result.source_text + "\n\n" + self.result.source_provider)
            self.more_text.setVisible(self.more.isChecked())
            self.resize_to_content()
            return
        if not self.presentation:
            return
        view = self.presentation
        synonyms = [s for s in view.primary.synonyms if s.casefold() != view.entry.headword.casefold()]
        self.more_text.setText("同义词: " + (", ".join(synonyms) or "—") + "\n\n" + view.primary.source)
        expanded = self.more.isChecked()
        self.more_text.setVisible(expanded)
        self.entry_combo.setVisible(expanded and len(self.result.entries) > 1)
        self.sense_combo.setVisible(expanded and len(view.entry.senses) > 1)
        self.resize_to_content()

    def reading_view_key(self):
        return (self.result.source_text, self.store.get("sentence_view", "structure"),
                self.store.profile().target_language)

    def reading_view(self):
        key = self.reading_view_key()
        if self._reading_view and self._reading_view[0] == key:
            mode = self._reading_view[1]
        else:
            mode = "english" if key[1] in LEARNING_VIEWS else "structure"
        return "learning" if mode == "english" and key[2] != "en" else mode

    def check_sentence_view(self, view):
        self.native_view.setChecked(view == "native")
        self.english_view.setChecked(view in LEARNING_VIEWS or view == "structure")

    def update_language_controls(self):
        profile = self.store.profile()
        native = language_name(profile.native_language)
        learning = language_name(profile.target_language)
        self.native_view.setText(native + "译文")
        self.native_view.setToolTip("翻译为设置中的母语：" + native)
        label = ("英文" if profile.target_language == "en" else learning) + "解释"
        self.english_view.setText(label if self.reading_view() in LEARNING_VIEWS else "原句")
        for control in (self.chinese, self.gloss_chinese):
            control.setText(BADGES.get(profile.native_language, "母"))
            control.setToolTip("查看" + native + "母语释义 · Ctrl+H")

    def request_sentence_view(self, mode):
        self.check_sentence_view(self.result.view if self.result.kind == "sentence" else None)
        mode = self.reading_view() if mode == "english" else mode
        self.sentence_view_requested.emit(mode)

    def eventFilter(self, watched, event):
        if self._text_regions.get("source", (None,))[0] is watched:
            kind = event.type()
            if kind == QEvent.Type.KeyPress and event.key() in {Qt.Key.Key_Tab, Qt.Key.Key_Backtab}:
                QTimer.singleShot(0, self.reveal_focused_source_link)
            if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._phrase_press = event.position().toPoint()
            if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                start, self._phrase_press = self._phrase_press, None
                if start is not None and (event.position().toPoint() - start).manhattanLength() >= QApplication.startDragDistance():
                    QTimer.singleShot(0, self.request_fragment)
        return super().eventFilter(watched, event)

    def reveal_focused_source_link(self):
        widget, _ = self._text_regions.get("source", (None, ""))
        if widget is None or not widget.hasFocus() or not widget.hasSelectedText() or not self.scroll.verticalScrollBar().maximum():
            return
        document = widget.findChild(QTextDocument)
        if document is None:
            return
        position = widget.selectionStart()
        block = document.findBlock(position)
        line = block.layout().lineForTextPosition(position - block.position()) if block.isValid() else None
        if line is not None and line.isValid():
            top = document.documentLayout().blockBoundingRect(block).top()
            padding = max(0, (widget.contentsRect().height() - document.size().height()) / 2)
            center = widget.contentsRect().top() + padding + top + line.y() + line.height() / 2
            y = widget.mapTo(self.content, QPoint(0, round(center))).y()
            self.scroll.ensureVisible(0, y, 0, round(line.height() / 2) + 2)

    def request_fragment(self):
        widget, source = self._text_regions.get("source", (None, ""))
        if widget is None:
            return
        space_map = str.maketrans({"\u2029": "\n", "\xa0": " "})
        selection = widget.selectedText().translate(space_map)
        chosen = selection.strip()
        offset = -1
        if chosen:
            units = widget.selectionStart()
            if units >= 0:
                prefix = source.encode("utf-16-le")[:units * 2].decode("utf-16-le", errors="ignore")
                offset = len(prefix) + len(selection) - len(selection.lstrip())
            if offset < 0 or source[offset:offset + len(chosen)].translate(space_map) != chosen:
                return
        tokens = re.findall(r"[^\W\d_]+|\d+(?:[.,]\d+)?", chosen)
        cjk = re.findall(r"[\u3040-\u30ff\u3400-\u9fff]", chosen)
        if offset >= 0 and (len(tokens) >= 2 or len(cjk) >= 2):
            self.trail.clear()
            self._source_link_return = None
            self._source_note_page = None
            self._fragment_note = None
            self.inline_gloss.hide()
            self.refresh_save_actions()
            self.fragment_text.hide()
            self._selected_span = (offset, offset + len(chosen))
            self._fragment_pending = True
            self.resize_to_content()
            self.fragment_requested.emit(offset, offset + len(chosen))

    def show_fragment_translation(self, span, translation):
        self.show_fragment_translations(((span, translation),))

    def show_fragment_translations(self, results):
        results = tuple(results)
        self._fragment_pending = False
        self._fragment_note = None
        self._source_note_page = None
        self.trail.clear()
        self.inline_gloss.hide()
        if len(results) == 1 and self.result.kind == "sentence":
            requested, result = results[0]
            definition = result if isinstance(result, str) else result.definition
            span = requested if isinstance(result, str) else result.span
            source = self.result.source_text
            if definition and span and 0 <= span[0] < span[1] <= len(source):
                start, end = span
                origin = "" if isinstance(result, str) else result.source
                self._fragment_note = ReadingNote(source, start, end, definition, origin)
                widget, _ = self._text_regions.get("source", (None, ""))
                if widget is not None and self._selected_span != (start, end):
                    widget.setSelection(0, 0)
                self._selected_span = (start, end)
        if self._selected_span and "source" in self._text_regions:
            widget, source = self._text_regions["source"]
            self.set_linked_text(widget, "source", source)
        self.fragment_text.setText("\n\n".join(
            result if isinstance(result, str) else result.display for _, result in results))
        self.fragment_text.show()
        self.refresh_save_actions()
        self.resize_to_content()

    def native_hints(self, term, source, pos=None, fallback=()):
        native = self.store.profile().native_language
        lookup = getattr(self.trail.dictionary, "native_hints", None)
        if lookup:
            return lookup(term, source, native, pos)
        lookup = getattr(self.trail.dictionary, "hints", None)
        return (lookup(term, pos) if lookup else fallback) if native == "zh" and source == "en" else ()

    def render_sentence(self, update_source=True):
        self.word.clear()
        self.word.hide()
        self.word.setToolTip(self.result.source_text)
        self.sentence_switch.show()
        if self.result.view in LEARNING_VIEWS or self.result.view == "structure":
            self._reading_view = (self.reading_view_key(), self.result.view)
        self.update_language_controls()
        self.check_sentence_view(self.result.view)
        self.structure_notice.hide()
        explanation = self.result.learning_explanation or self.result.english_explanation
        if self.result.view == "structure" and self.result.reading_guide:
            guide = self.result.reading_guide
            self.english_view.setText("原句")
            self.english_view.setToolTip("查看原句、主干和连接词")
            self.definition.setStyleSheet("")
            if update_source:
                self.set_linked_text(self.definition, "source", self.result.source_text)
            self.source.setText("粗体标主干 · 下划线标连接词" if guide.main_spans else "原文点词 · 主干未标注")
            self.source.setToolTip(guide.limitations)
            notice = guide.structure_notice
            if notice:
                self.structure_notice.setText(notice)
                self.structure_notice.show()
        elif self.result.view in LEARNING_VIEWS and explanation:
            self.match.setTextFormat(Qt.TextFormat.RichText)
            self.match.setStyleSheet("font-size: 13px")
            self.set_linked_text(self.match, "source", self.result.source_text)
            self.match.show()
            self.definition.setStyleSheet("")
            self.set_linked_text(self.definition, "definition", explanation)
            self.source.setText(language_name(self.result.target_language) + "解释 · 联网")
            self.source.setToolTip(self.result.source_provider)
        elif self.result.view in LEARNING_VIEWS and self.result.reading_guide:
            guide = self.result.reading_guide
            self.definition.setTextFormat(Qt.TextFormat.RichText)
            self.definition.setStyleSheet("")
            self.set_linked_text(self.definition, "source", self.result.source_text)
            self.english_view.setText(("英文" if self.store.profile().target_language == "en" else language_name(self.store.profile().target_language)) + "阅读")
            self.english_view.setToolTip("保留原句，点击词语查看释义。整句学习语言解释可在设置中接入句子服务。")
            self.source.setText("词典阅读 · 离线")
            self.source.setToolTip(guide.source + "\n" + guide.limitations)
        else:
            self.definition.setTextFormat(Qt.TextFormat.PlainText)
            self.definition.setStyleSheet("")
            self.definition.setText(self.result.translation or self.result.message)
            online = self.result.source_attribution == "用户配置的联网句子服务"
            self.source.setText("译文 · 联网" if online else "基础译文 · 离线" if self.result.translation else "句子服务未就绪")
            self.source.setToolTip(self.result.source_provider)
        if self.result.translation and self.result.message:
            self.status.setText(self.result.message)
            self.status.show()
        self.resize_to_content()

    def linked_sentence(self, text):
        return self.linked_text(text, "source", self._selected_span)

    def enable_word_links(self, widget):
        widget.setTextInteractionFlags(MOUSE_WORD_LINKS)
        widget.linkActivated.connect(self.explain_expression)

    def set_linked_text(self, widget, region, text):
        selection = None
        if region == "source":
            if self._text_regions.get(region) == (widget, text) and widget.hasSelectedText():
                selection = (widget.selectionStart(), self.text_units(widget.selectedText()))
            widget.setTextInteractionFlags(MOUSE_WORD_LINKS | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
            widget.setAccessibleDescription("Tab 或 Shift+Tab 选词，Enter 查词，Alt+左方向键返回。")
            widget.setToolTip("单击查词，拖选短语后松开查看释义。Tab 选词，Enter 查词，Alt+左方向键返回。")
        self._text_regions[region] = (widget, text)
        widget.setTextFormat(Qt.TextFormat.RichText)
        span = self._selected_span if region == "source" else self._region_selections.get(region)
        widget.setText(self.linked_text(text, region, span))
        if selection is not None:
            widget.setSelection(*selection)

    @staticmethod
    def text_units(text):
        return len(text.encode("utf-16-le")) // 2

    def linked_text(self, text, region, selected_span=None):
        """Keep source order and punctuation intact; glosses appear only on demand."""
        expressions = self.result.reading_guide.expressions if region == "source" and self.result.reading_guide and self.result.view != "structure" else ()
        phrases = sorted({item.term for item in expressions if " " in item.term}, key=len, reverse=True)
        pattern = (r"(?P<identifier>`[A-Za-z_][A-Za-z0-9_.]*`|(?<![A-Za-z0-9_])"
                   r"(?=[A-Za-z0-9_]*[0-9_])(?=[A-Za-z0-9_]*[A-Za-z_])[A-Za-z0-9_]+)|")
        if phrases:
            pattern += r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b|"
        pattern += r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’-][A-Za-zÀ-ÖØ-öø-ÿ]+)*|[\u3040-\u30ff\u3400-\u9fff]+"
        parts, end = [], 0
        dark = bool(QApplication.instance().property("lingolite_dark"))
        text_color = "#f1f6ff" if dark else "#142544"
        matches = []
        runs = list(re.finditer(pattern, text, re.I))
        candidates = [m.group()[i:i+size] for m in runs if re.match(r"[\u3040-\u30ff\u3400-\u9fff]", m.group())
                      for i in range(min(len(m.group()), 1800)) for size in range(1, min(12, len(m.group())-i)+1)]
        exact = getattr(self.trail.dictionary, "exact_terms_languages", None)
        known = exact(candidates, self.region_language(region)) if candidates and exact else set()
        for match in runs:
            value = match.group()
            if re.match(r"[\u3040-\u30ff\u3400-\u9fff]", value):
                index = 0
                while index < len(value):
                    term = next((value[index:index+size] for size in range(min(12, len(value)-index), 0, -1)
                                 if value[index:index+size] in known), value[index])
                    matches.append((match.start()+index, match.start()+index+len(term), term, False))
                    index += len(term)
            else:
                matches.append((match.start(), match.end(), value, match.lastgroup == "identifier"))
        for start, finish, term, identifier in matches:
            parts.append(escape(text[end:start]))
            selected = bool(selected_span and selected_span[0] <= start and finish <= selected_span[1])
            emphasis = ("color:#ffdda0;background-color:#4b351e;font-weight:600;" if dark else
                        "color:#623b0d;background-color:#ffdf9c;font-weight:600;") if selected else f"color:{text_color};"
            href = f"word:{quote(term)}#{start}" if region == "source" else f"lookup:{region}:{start}:{quote(term)}#{self.link_token(text)}"
            guide = self.result.reading_guide if region == "source" else None
            main = guide and any(start < right and finish > left for left, right in guide.main_spans)
            connector = guide and any(start < right and finish > left for left, right in guide.connector_spans)
            weight = "font-weight:bold;" if main else ""
            decoration = "underline" if connector else "none"
            if identifier:
                parts.append(f'<span style="{emphasis}">{escape(term)}</span>')
            else:
                parts.append(f'<a href="{href}" style="{emphasis}{weight}text-decoration:{decoration}">{escape(term)}</a>')
            end = finish
        parts.append(escape(text[end:]))
        return f'<span style="white-space:pre-wrap;color:{text_color}">' + "".join(parts) + '</span>'

    def region_language(self, region):
        if region == "gloss" and self.trail.current:
            return self.trail.current.entry.definition_language
        if region in {"source", "example"}:
            return self.result.source_language
        return self.result.target_language

    @staticmethod
    def link_token(text):
        return hashlib.blake2s(text.encode("utf-8"), digest_size=6).hexdigest()

    def explain_expression(self, link):
        region = "source"
        token = None
        if link.startswith("lookup:"):
            fields = link.split(":", 3)
            if len(fields) != 4 or fields[1] not in {"definition", "example", "gloss"} or not fields[2].isdigit():
                return
            encoded, separator, token = fields[3].rpartition("#")
            if not separator:
                return
            region, start, term = fields[1], int(fields[2]), unquote(encoded)
        elif link.startswith("word:"):
            payload, separator, offset = link[5:].rpartition("#")
            if separator and offset.isdigit():
                term, start = unquote(payload), int(offset)
            else:
                term = unquote(link[5:])
                found = re.search(r"(?<![A-Za-z])" + re.escape(term) + r"(?![A-Za-z])", self.result.source_text, re.I)
                start = found.start() if found else -1
        else:
            return
        if region == "gloss":
            page = self.trail.current
            if page is None:
                return
            text = page.definition
        else:
            text = self.result.source_text if region == "source" else self._text_regions.get(region, (None, ""))[1]
        if token is not None and token != self.link_token(text):
            return
        end = start + len(term)
        span = (start, end) if start >= 0 and text[start:end].casefold() == term.casefold() else None
        if region != "source" and span is None:
            return  # A stale link from a replaced definition cannot navigate.
        self.internal_interaction.emit()
        self._fragment_pending = False
        self._fragment_note = None
        self.fragment_text.hide()
        try:
            source_language = self.region_language(region)
            target_language = self.store.profile().target_language
            if region == "source" and span is not None and self.result.kind == "sentence":
                guide = self.result.reading_guide
                pos = dict(guide.word_parts).get(start, "") if guide else ""
                entry = self.trail.resolve_in_context(term, text, span, source_language, target_language,
                                                      part_of_speech=pos)
            else:
                entry = self.trail.resolve(term, source_language, target_language)
        except (OSError, ValueError, RuntimeError):
            self.status.setText("词典读取失败，请稍后重试。")
            self.status.show()
            self.resize_to_content()
            return
        if self.status.text() == "词典读取失败，请稍后重试。":
            self.status.hide()
        if region == "gloss":
            self.trail.current.selected_span = span
            self.trail.current.scroll = self.scroll.verticalScrollBar().value()
        else:
            self._selected_span = (entry.context_span or span) if region == "source" else None
            self._region_selections.clear()
            if region != "source":
                self._region_selections[region] = span
            self._source_link_return = None
            if region == "source" and span is not None:
                widget, _ = self._text_regions.get("source", (None, ""))
                position = self.text_units(text[:start])
                if (widget is not None and widget.hasFocus() and widget.selectionStart() == position
                        and widget.selectedText() == term):
                    self._source_link_return = (widget, position, self.text_units(term), self.scroll.verticalScrollBar().value())
        page = self.trail.open(term, entry, root=region != "gloss")
        if region != "gloss":
            self._source_note_page = page if region == "source" else None
        self.gloss_context.blockSignals(True)
        self.gloss_context.setChecked(False)
        self.gloss_context.blockSignals(False)
        self.render_gloss()
        self.inline_gloss.show()
        self.refresh_sentence_highlight()
        self.resize_to_content()
        if region == "source" and self._source_link_return is not None:
            self.gloss_back.setFocus(Qt.FocusReason.TabFocusReason)
            self.scroll.ensureWidgetVisible(self.gloss_back)

    def show_pronunciation(self, widget, pronunciation, language, headword):
        text = pronunciation.strip()
        if text and language == "en" and not text.startswith(("/", "[")):
            text = "/" + text + "/"
        widget.setText(text)
        widget.setToolTip("离线词典音标 / 读音 · 对应词头：" + headword)
        widget.setVisible(bool(text))

    def render_gloss(self):
        self.refresh_save_actions()
        page = self.trail.current
        if page is None:
            return
        from .dictionary import normalize
        entry = page.active_entry
        title = page.term if normalize(page.term) == entry.key else page.term + " → " + entry.key
        self.gloss_term.setText(self.gloss_term.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, 130))
        self.show_pronunciation(self.gloss_pronunciation, entry.pronunciation, entry.source_language, entry.key)
        sense = entry.senses[page.sense_index] if entry.senses else None
        self.gloss_term.setToolTip(title + "\n" + (sense.source if sense else entry.source))
        count = len(entry.senses)
        self.fill_sources(self.gloss_source_combo,
                          [book.book_title for book in (page.entry, *page.entry.other_books)], page.book_index)
        self.gloss_sense.setVisible(count > 1)
        self.gloss_sense.setToolTip(f"{POS.get(sense.part_of_speech, '')} · {page.sense_index+1}/{count} · 点击查看其他词义" if sense else "")
        self.gloss_back.setToolTip("返回上一个词 · Alt+Left" if len(self.trail.pages) > 1 else "返回原文 · Alt+Left")
        self.gloss_definition.setTextFormat(Qt.TextFormat.RichText if entry.found else Qt.TextFormat.PlainText)
        self.gloss_definition.setText(self.linked_text(page.definition, "gloss", page.selected_span) if entry.found else page.definition)
        hints = self.native_hints(entry.key, entry.source_language, sense.part_of_speech if sense else None, entry.chinese_hints)
        recommended = entry.recommended_index is not None and page.sense_index == entry.recommended_index
        candidates = bool(entry.context_span and entry.context_chinese and not entry.senses)
        contextual_chinese = entry.context_chinese if (
            (recommended or candidates) and self.store.profile().native_language == "zh"
        ) else ""
        hint = "\n".join(hints)
        if entry.context_reason and not contextual_chinese and hint:
            hint = "词典候选释义\n" + hint
        self.gloss_hint.setText(contextual_chinese or hint or "暂无离线" + language_name(self.store.profile().native_language) + "释义。")
        self.gloss_hint.setVisible(self.chinese.isChecked())
        if contextual_chinese and recommended:
            self.gloss_hint.setToolTip("与当前推荐义项对应")
        elif contextual_chinese:
            self.gloss_hint.setToolTip("可能的用法，请结合原句判断。")
        else:
            self.gloss_hint.setToolTip("当前词的母语词典释义，可能包含多个义项。")
        self.gloss_context.setVisible(recommended and bool(entry.context_reason))
        self.gloss_reason.setText(entry.context_reason)
        self.gloss_reason.setVisible(bool(entry.context_reason) and recommended and self.gloss_context.isChecked())
        self.gloss_chinese.blockSignals(True)
        self.gloss_chinese.setChecked(self.chinese.isChecked())
        self.gloss_chinese.blockSignals(False)

    def change_gloss_source(self, index):
        page = self.trail.current
        if page and 0 <= index <= len(page.entry.other_books):
            self.internal_interaction.emit()
            page.book_index = index
            page.sense_index = page.active_entry.recommended_index or 0
            page.selected_span = None
            self.render_gloss()
            self.resize_to_content()

    def next_gloss_sense(self):
        page = self.trail.current
        if page and len(page.active_entry.senses) > 1:
            self.internal_interaction.emit()
            page.sense_index = (page.sense_index + 1) % len(page.active_entry.senses)
            page.selected_span = None
            self.render_gloss()
            self.resize_to_content()

    def refresh_sentence_highlight(self):
        for region, (widget, text) in self._text_regions.items():
            span = self._selected_span if region == "source" else self._region_selections.get(region)
            widget.setText(self.linked_text(text, region, span))
            widget.clearFocus()
        self.render_gloss()

    def go_back(self):
        if self._fragment_pending or not self.fragment_text.isHidden():
            self.hide_gloss()
            return
        if not self.trail.current:
            self.step_sense(-1)
            return
        self.internal_interaction.emit()
        page = self.trail.back()
        if page is None:
            self.hide_gloss()
            return
        self.render_gloss()
        self.resize_to_content()
        self.scroll.verticalScrollBar().setValue(page.scroll)

    def hide_gloss(self):
        self.internal_interaction.emit()
        return_link, self._source_link_return = self._source_link_return, None
        self._fragment_pending = False
        self._fragment_note = None
        self._source_note_page = None
        self._selected_span = None
        self._region_selections.clear()
        self.trail.clear()
        self.inline_gloss.hide()
        self.fragment_text.hide()
        widget, _ = self._text_regions.get("source", (None, ""))
        if widget is not None and widget.hasSelectedText():
            widget.setSelection(0, 0)
        self.refresh_sentence_highlight()
        self.resize_to_content()
        if return_link is not None and return_link[0] is widget:
            widget, position, length, scroll = return_link
            widget.setFocus(Qt.FocusReason.TabFocusReason)
            widget.setSelection(position, length)
            self.scroll.verticalScrollBar().setValue(scroll)

    def save_target(self):
        page = self.trail.current
        if page is not None:
            entry = page.active_entry
            if entry.found and entry.senses:
                return entry.headword or entry.key, entry.senses[page.sense_index]
        elif self.presentation is not None:
            return self.presentation.entry.headword, self.presentation.primary
        return None

    def reading_note_target(self, vocabulary_sense):
        if self._fragment_note is not None:
            return self._fragment_note
        page = self.trail.current
        if vocabulary_sense is None or page is None or page is not self._source_note_page or not self._selected_span:
            return None
        start, end = self._selected_span
        _, sense = vocabulary_sense
        entry = page.active_entry
        hint = (entry.context_chinese if entry.recommended_index == page.sense_index and
                self.store.profile().native_language == "zh" else "")
        definition = "\n".join(filter(None, (sense.definition, hint)))
        return ReadingNote(self.result.source_text, start, end, definition, sense.source)

    def refresh_save_actions(self):
        if self.status.text() == SAVE_ERROR_MESSAGE:
            self.status.clear()
            self.status.hide()
            self.resize_to_content()
        target = self.save_target()
        note = self.reading_note_target(target)
        button = self.gloss_save if self.trail.current is not None else self.save
        for control in (self.save, self.gloss_save):
            active = control is button and (target is not None or note is not None)
            control.setEnabled(active)
            control.setVisible(active)
        if target is None and note is None:
            return
        try:
            saved = self.store.has_reading_note(note) if note else self.store.has_saved_sense(target[0], target[1].id)
        except sqlite3.Error:
            saved = False
        action = "已保存" if saved else "保存"
        if note:
            term = button.fontMetrics().elidedText(note.term, Qt.TextElideMode.ElideRight, 190)
            tooltip = f"{action}「{term}」及原句到本机 · Ctrl+S"
        else:
            tooltip = f"{action} {target[0]} 的当前义项 · Ctrl+S"
        button.setText("✓" if saved else "＋")
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)

    def save_current(self):
        target = self.save_target()
        note = self.reading_note_target(target)
        if target is None and note is None:
            return
        try:
            if note:
                self.store.save_reading_note(note, target)
            else:
                self.store.save_sense(*target)
        except Exception:
            self.status.setText(SAVE_ERROR_MESSAGE)
            self.status.show()
            self.resize_to_content()
            return
        self.refresh_save_actions()

    def open_menu(self, point=None):
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        menu.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        menu.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
        actions = (("输入 / 粘贴…", lambda: self.show_input(True)),
                   ("收起详情" if self.more.isChecked() else "原文与来源" if self.result.kind == "sentence" else "更多义项与来源", self.more.toggle),
                   ("取消固定" if self.pin.isChecked() else "固定窗口", self.pin.toggle),
                   ("生词本", self.vocabulary_requested.emit), ("设置", self.settings_requested.emit))
        for title, callback in actions:
            action = QAction(title, menu)
            action.triggered.connect(callback)
            menu.addAction(action)
        if self._manual_size:
            menu.addAction("恢复自动大小", self.reset_size)
        source_picker = self.gloss_source_combo if self.trail.current else self.source_combo
        if source_picker.count() > 1 and (self.trail.current or self.result.entries):
            sources = menu.addMenu("其他词典")
            for index in range(source_picker.count()):
                action = sources.addAction(source_picker.itemText(index))
                action.setCheckable(True)
                action.setChecked(index == source_picker.currentIndex())
                action.triggered.connect(lambda _checked=False, index=index: source_picker.setCurrentIndex(index))
        menu.exec(point if isinstance(point, QPoint) else self.menu_button.mapToGlobal(QPoint(0, self.menu_button.height())))

    def contextMenuEvent(self, event):
        self.open_menu(event.globalPos())

    def reset_size(self):
        self._manual_size = {}
        self.store.set(POPUP_LAYOUT_SIZE_KEY, {})
        self.resize_to_content()

    @staticmethod
    def widget_height(widget, width):
        preferred = widget.heightForWidth(width) if widget.hasHeightForWidth() else -1
        return max(widget.minimumSizeHint().height(), preferred if preferred >= 0 else widget.sizeHint().height(), 0)

    def body_height(self, width):
        widgets = [self.body.itemAt(i).widget() for i in range(self.body.count())]
        heights = [self.widget_height(widget, width - 2) for widget in widgets if not widget.isHidden()]
        margins = self.body.contentsMargins()
        return (sum(heights) + max(0, len(heights) - 1) * self.body.spacing() +
                margins.top() + margins.bottom() + self.scroll.frameWidth() * 2 + 4)

    def fit_optional_content(self, panel_width, body_width, body_budget):
        constrained = "height" in self._manual_size and not self.more.isChecked()
        if self.result.kind == "sentence":
            self.more_text.hide()
            self.definition.show()
            self.match.setVisible("source" in self._text_regions and self._text_regions["source"][0] is self.match)
            if self.trail.current:
                self.gloss_pronunciation.hide()
                self.gloss_reason.setVisible(self.gloss_context.isChecked() and not self.gloss_context.isHidden())
            if self.trail.current:
                if self.gloss_pronunciation.text() and panel_width >= 300:
                    self.gloss_pronunciation.show()
                    if constrained and self.body_height(body_width) > body_budget:
                        self.gloss_pronunciation.hide()
            if self.more.isChecked():
                self.more_text.show()
                if constrained and self.body_height(body_width) > body_budget:
                    self.more_text.hide()
        view = self.presentation
        if view:
            expanded = self.more.isChecked()
            optional = (
                (self.match, bool(view.entry.grammar)),
                (self.example, bool(view.example) and (expanded or panel_width >= 300)),
                (self.entry_combo, expanded and len(self.result.entries) > 1),
                (self.sense_combo, expanded and len(view.entry.senses) > 1),
                (self.more_text, expanded or panel_width >= 390 and bool(view.primary.synonyms)),
            )
            for widget, _ in optional:
                widget.hide()
            for widget, allowed in optional:
                if allowed:
                    widget.show()
                    if self.body_height(body_width) > body_budget and (constrained or not expanded):
                        widget.hide()
            self.source.setVisible(not constrained or (panel_width >= 300 and body_budget >= 90))

    def set_heading(self, title):
        self.word.setStyleSheet("font-size: 14px; font-weight: 600;" if title == NAME_EN else "")
        self.word.setAccessibleName(title)
        self.word.setToolTip(title)
        self.word.setText(title)

    def update_header_mark(self):
        dark = bool(QApplication.instance().property("lingolite_dark"))
        mark = inline_selection_icon(dark)
        self.header_mark.setPixmap(mark.pixmap(self.header_mark.size(), self.devicePixelRatioF()))

    def resize_to_content(self):
        margins = self.outer.contentsMargins()
        screen = QApplication.screenAt(self._anchor or self.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else QRect(0, 0, 1100, 800)
        panel_width = max(MIN_PANEL_WIDTH, min(
            self._manual_size.get("width", PANEL_WIDTH), MAX_PANEL_WIDTH, area.width() - 12))
        width = panel_width - margins.left() - margins.right()
        self.content.setFixedWidth(width)
        available = area.height()
        cap = min(300 if self.result.kind == "sentence" else 420 if self.more.isChecked() else 200, available-160)
        self.outer.activate()
        chrome = self.outer.sizeHint().height() - self.scroll.height()
        preferred_height = self._manual_size.get("height")
        budget = max(60, cap) if preferred_height is None or self.more.isChecked() else preferred_height - chrome
        budget = min(budget, max(22, available - chrome - 12))
        self.fit_optional_content(panel_width, width, budget)
        height = self.body_height(width)
        self.outer.activate()
        # Drag height selects how much information to display. The rendered
        # content determines the actual height, including after a new lookup.
        self.scroll.setFixedHeight(max(22, min(height, available - chrome - 12)))
        self.outer.activate()
        # Qt gives expanding top-level windows a 100 px floor in adjustSize.
        # Short results should follow the layout's actual height.
        self.resize(panel_width, self.outer.sizeHint().height())
        if not self.word.isHidden() and self.word.accessibleName():
            self.outer.activate()
            self.word.setText(self.word.fontMetrics().elidedText(
                self.word.accessibleName(), Qt.TextElideMode.ElideRight, self.word.width()))
        if self._resize_drag is None:
            self.reposition()

    def reposition(self, point=None):
        point = point or self._anchor or self.pos()
        screen = QApplication.screenAt(point) or QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry().adjusted(6, 6, -6, -6)
        x, y = clamped_position(point.x(), point.y(), self.width(), self.height(), area.x(), area.y(), area.width(), area.height())
        self.move(x, y)

    def open_near_cursor(self, interactive=False, point=None):
        self.interactive = interactive
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, not interactive)
        self._anchor = point or QCursor.pos() + QPoint(10, 16)
        self.search_bar.setVisible(interactive)
        self.resize_to_content()
        self.show()
        if interactive:
            self.activateWindow()
            self.search.setFocus()
            self.search.selectAll()

    def focus_reading(self):
        """Let a deliberate hotkey press enter the passive reading popup."""
        if self.interactive or not self.sentence_switch.isVisible():
            return False
        self.interactive = True
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.activateWindow()
        source, _ = self._text_regions.get("source", (None, ""))
        target = source if source is not None and source.isVisible() else self.english_view
        target.setFocus(Qt.FocusReason.TabFocusReason)
        return True

    def dismiss(self):
        self.finish_resize()
        self.hide()
        self.result = LookupResult("")
        self.search.clear()
        self.set_heading(NAME_EN)
        self.definition.setText("划选中文、日语、德语或英语，松开鼠标即可查看。")
        self.more.setChecked(False)
        self.search_bar.hide()
        self.set_empty()
        self.dismissed.emit()

    def closeEvent(self, event):
        self.dismiss()
        event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self.resize_edges(event.position().toPoint())
            if edges:
                self._resize_drag = (edges, event.globalPosition().toPoint(), self.geometry(), self._manual_size.copy())
                if QApplication.platformName() == "windows":
                    self.grabMouse()
                event.accept()
                return
            if event.position().y() < 40 and self.windowHandle():
                self.windowHandle().startSystemMove()
        super().mousePressEvent(event)

    def resize_edges(self, point):
        if point.x() >= self.width() - 18 and point.y() >= self.height() - 18:
            return Qt.Edge.BottomEdge | Qt.Edge.RightEdge
        edge = Qt.Edge(0)
        if point.x() < RESIZE_MARGIN:
            edge |= Qt.Edge.LeftEdge
        elif point.x() >= self.width() - RESIZE_MARGIN:
            edge |= Qt.Edge.RightEdge
        if point.y() < RESIZE_MARGIN:
            edge |= Qt.Edge.TopEdge
        elif point.y() >= self.height() - RESIZE_MARGIN:
            edge |= Qt.Edge.BottomEdge
        return edge

    def mouseMoveEvent(self, event):
        if self._resize_drag is None:
            edges = self.resize_edges(event.position().toPoint())
            horizontal = edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge)
            vertical = edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge)
            if horizontal and vertical:
                diagonal = edges in (Qt.Edge.TopEdge | Qt.Edge.LeftEdge, Qt.Edge.BottomEdge | Qt.Edge.RightEdge)
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if diagonal else Qt.CursorShape.SizeBDiagCursor)
            elif horizontal or vertical:
                self.setCursor(Qt.CursorShape.SizeHorCursor if horizontal else Qt.CursorShape.SizeVerCursor)
            else:
                self.unsetCursor()
            super().mouseMoveEvent(event)
            return
        edges, start, initial, _ = self._resize_drag
        point = event.globalPosition().toPoint()
        screen = QApplication.screenAt(initial.center()) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry().adjusted(6, 6, -6, -6)
            point.setX(max(area.left(), min(area.right(), point.x())))
            point.setY(max(area.top(), min(area.bottom(), point.y())))
        delta = point - start
        if edges & Qt.Edge.LeftEdge:
            self._manual_size["width"] = initial.width() - delta.x()
        elif edges & Qt.Edge.RightEdge:
            self._manual_size["width"] = initial.width() + delta.x()
        if edges & Qt.Edge.TopEdge:
            self._manual_size["height"] = initial.height() - delta.y()
        elif edges & Qt.Edge.BottomEdge:
            self._manual_size["height"] = initial.height() + delta.y()
        if edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
            self._manual_size["width"] = max(MIN_PANEL_WIDTH, min(MAX_PANEL_WIDTH, self._manual_size["width"]))
        if edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge):
            self._manual_size["height"] = max(1, self._manual_size["height"])
        self.resize_to_content()
        left = initial.right() - self.width() + 1 if edges & Qt.Edge.LeftEdge else initial.left()
        top = initial.bottom() - self.height() + 1 if edges & Qt.Edge.TopEdge else initial.top()
        self.move(left, top)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._resize_drag:
            self.finish_resize()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def finish_resize(self):
        if self._resize_drag is None:
            return
        previous_size = self._resize_drag[3]
        self._resize_drag = None
        if self.mouseGrabber() is self:
            self.releaseMouse()
        self.unsetCursor()
        self._anchor = self.pos()
        if self._manual_size != previous_size:
            self.store.set(POPUP_LAYOUT_SIZE_KEY, self._manual_size)
        self.reposition()

    def event(self, event):
        handled = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, "header_mark"):
            self.update_header_mark()
        return handled

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "header_mark"):
            self.update_header_mark()
        if event.type() == QEvent.Type.PaletteChange and getattr(self, "_text_regions", None):
            self.refresh_sentence_highlight()
        if event.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                self.interactive = True
            elif self.interactive and not self.pin.isChecked():
                QTimer.singleShot(100, self._hide_if_inactive)

    def _hide_if_inactive(self):
        if self.isVisible() and not self.isActiveWindow() and not self.pin.isChecked() and not QApplication.activePopupWidget():
            self.dismiss()
