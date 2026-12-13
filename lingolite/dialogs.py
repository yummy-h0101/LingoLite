from __future__ import annotations
import json
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSlider, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)
from .dictionary import DATA_DIR
from . import __version__
from .brand import NAME_EN
from .storage import UserStore
from .windows import parse_hotkey
from .theme import label, apply_theme, SelectionMark
from .languages import LANGUAGES, NATIVE_NAMES

class SettingsDialog(QDialog):
    def __init__(self, store: UserStore, configure_hotkey, parent=None, startup=None):
        super().__init__(parent)
        self.store, self.configure_hotkey = store, configure_hotkey
        self.setWindowTitle(f"{NAME_EN} · 设置")
        self.setMinimumWidth(440)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(14)
        banner = QFrame()
        banner.setObjectName("settingsBrand")
        brand = QHBoxLayout(banner)
        brand.setContentsMargins(12, 10, 14, 10)
        brand.setSpacing(10)
        brand.addWidget(SelectionMark(50, animate=True))
        title = QVBoxLayout()
        title.setSpacing(1)
        title.addWidget(label("设置", "settingsTitle", False))
        title.addWidget(label(NAME_EN, "caption", False))
        brand.addLayout(title, 1)
        root.addWidget(banner)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        root.addWidget(scroll)
        area = QApplication.primaryScreen().availableGeometry()
        self.resize(540, min(760, max(360, area.height()-90)))
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(9)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.addRow(label("取词与快捷键", "settingsSection", False))
        self.hotkey = QLineEdit(store.get("hotkey", "Ctrl+Alt+E"))
        form.addRow("全局快捷键", self.hotkey)
        self.automatic = QCheckBox("划选或双击后直接显示结果")
        self.automatic.setChecked(store.get("automatic_selection", True))
        form.addRow("自动取词", self.automatic)
        from .autostart import StartupRegistration
        self.startup = startup or StartupRegistration(store.path.parent)
        self.autostart = QCheckBox("登录 Windows 后自动在托盘运行")
        try:
            self.autostart.setChecked(self.startup.is_enabled())
        except OSError:
            self.autostart.setEnabled(False)
            self.autostart.setToolTip("无法读取当前 Windows 账户的启动设置。")
        form.addRow("开机自启动", self.autostart)
        self.document_copy = QCheckBox("取词失败时临时复制并恢复剪贴板")
        self.document_copy.setChecked(store.get("document_copy_fallback", True))
        self.document_copy.setToolTip("仅在 Word、WPS、PDF 阅读器及浏览器中，鼠标划选后的无障碍取词失败时使用。特殊剪贴板格式会跳过。")
        form.addRow("PDF / Word 兼容", self.document_copy)
        form.addRow(label("语言与释义", "settingsSection", False))
        self.mode = QComboBox()
        self.mode.addItems(["学习语言优先 · 按需查看母语", "学习语言释义 + 母语辅助"])
        self.mode.setCurrentIndex(1 if store.get("chinese_assistance", store.profile().explanation_level <= 1) else 0)
        form.addRow("解释方式", self.mode)
        self.native_language = QComboBox()
        for code, name in NATIVE_NAMES.items():
            self.native_language.addItem(name, code)
        native_index = self.native_language.findData(store.profile().native_language)
        self.native_language.setCurrentIndex(max(0, native_index))
        form.addRow("母语", self.native_language)
        self.learning_language = QComboBox()
        for code, name in NATIVE_NAMES.items():
            self.learning_language.addItem(name, code)
        self.learning_language.setCurrentIndex(max(0, self.learning_language.findData(store.profile().target_language)))
        form.addRow("学习语言", self.learning_language)
        swap = QPushButton("互换母语与学习语言")
        swap.clicked.connect(self.swap_languages)
        form.addRow("语言切换", swap)
        self.sentence_mode = QComboBox()
        for name, mode in (("英文原句和主干", "structure"),
                           ("整句母语译文", "native"), ("学习语言整句解释", "learning")):
            self.sentence_mode.addItem(name, mode)
        stored_view = store.get("sentence_view", "structure")
        self.sentence_mode.setCurrentIndex(max(0, self.sentence_mode.findData(
            {"english": "learning", "chunks": "structure"}.get(stored_view, stored_view))))
        form.addRow("句子默认显示", self.sentence_mode)
        form.addRow(label("词典与翻译服务", "settingsSection", False))
        dictionaries = QPushButton("导入 / 管理离线词典…")
        from .dictionary_dialog import DictionaryDialog
        dictionaries.clicked.connect(lambda: DictionaryDialog(store, self).exec())
        form.addRow("本地词库", dictionaries)
        self.offline_only = QCheckBox("仅用离线词典和翻译")
        self.offline_only.setToolTip("开启后不会调用联网模型。")
        self.offline_only.setChecked(store.get("offline_only", True))
        form.addRow("离线使用", self.offline_only)
        service = QPushButton("配置联网句子服务…")
        service.clicked.connect(lambda: SentenceServiceDialog(store, self).exec())
        form.addRow("可选联网服务", service)
        service.setEnabled(not self.offline_only.isChecked())
        self.offline_only.toggled.connect(lambda checked: service.setEnabled(not checked))
        model_import = QPushButton("导入其他语言的离线翻译包…")
        model_import.clicked.connect(self.import_model)
        form.addRow("离线语言包", model_import)
        form.addRow(label("外观与学习记录", "settingsSection", False))
        self.theme = QComboBox()
        self.theme.addItems(["跟随系统", "浅色", "深色"])
        self.theme.setCurrentIndex(["system", "light", "dark"].index(store.get("theme", "system")))
        form.addRow("外观", self.theme)
        transparency_row = QWidget()
        transparency_layout = QHBoxLayout(transparency_row)
        transparency_layout.setContentsMargins(0, 0, 0, 0)
        self.transparency = QSlider(Qt.Orientation.Horizontal)
        self.transparency.setRange(10, 50)
        self.transparency.setValue(store.get("transparency", 35))
        transparency_value = label(str(self.transparency.value()) + "%", "muted", False)
        self.transparency.valueChanged.connect(lambda value: transparency_value.setText(str(value) + "%"))
        transparency_layout.addWidget(self.transparency, 1)
        transparency_layout.addWidget(transparency_value)
        form.addRow("边缘透明度", transparency_row)
        self.progress = QCheckBox("存储单词查询次数（不存原始选句）")
        self.progress.setChecked(store.profile().store_progress)
        form.addRow("学习记录", self.progress)
        layout.addLayout(form)
        info = label("本地词典导入和点查无需账号，默认仅离线使用。\n"
                     "专业词库改善查词；整句译文自然程度仍受离线引擎限制。\n"
                     "PDF / Word 支持可选中的文字；扫描图片需要先做文字识别。\n"
                     "右键托盘可暂停自动划词；Ctrl+L 可手动输入。", "muted")
        layout.addWidget(info)
        self.error = label("", "muted")
        layout.addWidget(self.error)
        actions = QHBoxLayout()
        about = QPushButton("数据与许可")
        about.clicked.connect(lambda: AboutDialog(self).exec())
        actions.addWidget(about)
        actions.addStretch()
        save = QPushButton("保存设置")
        save.setObjectName("primary")
        save.clicked.connect(self.apply)
        actions.addWidget(save)
        root.addLayout(actions)

    def swap_languages(self):
        native, learning = self.native_language.currentData(), self.learning_language.currentData()
        self.native_language.setCurrentIndex(self.native_language.findData(learning))
        self.learning_language.setCurrentIndex(self.learning_language.findData(native))

    def apply(self):
        try:
            if self.native_language.currentData() == self.learning_language.currentData():
                raise ValueError("母语和学习语言请选择不同的语言。")
            value = self.hotkey.text().strip()
            parse_hotkey(value)
            if value != self.store.get("hotkey", "Ctrl+Alt+E"):
                self.configure_hotkey(value)
            self.store.set("hotkey", value)
            self.store.set("automatic_selection", self.automatic.isChecked())
            self.store.set("document_copy_fallback", self.document_copy.isChecked())
            self.store.set("offline_only", self.offline_only.isChecked())
            self.store.set("sentence_view", self.sentence_mode.currentData())
            self.store.set("theme", ["system", "light", "dark"][self.theme.currentIndex()])
            self.store.set("transparency", self.transparency.value())
            profile = self.store.profile()
            profile.explanation_level = 1 if self.mode.currentIndex() else 2
            profile.target_language = self.learning_language.currentData()
            profile.explanation_language = profile.target_language
            profile.store_progress = self.progress.isChecked()
            profile.native_language = self.native_language.currentData()
            self.store.set_profile(profile)
            self.store.set("chinese_assistance", profile.explanation_level <= 1)
            if self.autostart.isEnabled():
                enabled = self.autostart.isChecked()
                if enabled or self.startup.is_enabled():
                    self.startup.set_enabled(enabled)
            apply_theme(QApplication.instance(), self.store.get("theme", "system"), self.transparency.value())
            self.accept()
        except (ValueError, OSError) as error:
            self.error.setText(str(error))

    def import_model(self):
        from .sentences import install_translation_package
        from zipfile import BadZipFile
        filename, _ = QFileDialog.getOpenFileName(self, "导入离线翻译包", "", "Argos data package (*.argosmodel)")
        if filename:
            try:
                target = install_translation_package(Path(filename), self.store.path.parent / "models")
                self.error.setText("已导入 " + target.name + "。请选择对应母语和学习语言并保存。")
            except (ValueError, OSError, BadZipFile) as error:
                self.error.setText(str(error))


class SentenceServiceDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        values = store.get("sentence_service", {})
        self.setWindowTitle("联网句子服务")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox("使用联网服务翻译和解释句子")
        self.enabled.setChecked(values.get("enabled", False))
        layout.addWidget(self.enabled)
        form = QFormLayout()
        self.endpoint = QLineEdit(values.get("endpoint", "https://api.deepseek.com"))
        self.model = QLineEdit(values.get("model", "deepseek-flash"))
        self.model.setPlaceholderText("填写服务商提供的模型名称")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("已保存；留空保留原密钥" if values.get("encrypted_key") else "填写服务商的 API 密钥")
        form.addRow("服务地址", self.endpoint)
        form.addRow("模型", self.model)
        form.addRow("API 密钥", self.key)
        layout.addLayout(form)
        self.remove_key = QCheckBox("删除已保存密钥")
        layout.addWidget(self.remove_key)
        layout.addWidget(label("支持 DeepSeek 等兼容 Chat Completions / JSON 输出的服务。\n"
                               "开启后，仅将当前选句发送给你填写的服务；不发送全文或查询历史。\n"
                               "服务可能收费；密钥使用本机 Windows 账户加密，换电脑需重新填写。\n"
                               "未启用时不会联网；开启后如果请求失败，会显示原因。", "muted"))
        self.error = label("", "muted")
        layout.addWidget(self.error)
        actions = QHBoxLayout()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存")
        save.clicked.connect(self.apply)
        actions.addStretch()
        actions.addWidget(cancel)
        actions.addWidget(save)
        layout.addLayout(actions)

    def apply(self):
        from .providers import completion_url, encrypt_key
        from urllib.parse import urlsplit
        try:
            old = self.store.get("sentence_service", {})
            endpoint = completion_url(self.endpoint.text())
            encrypted = old.get("encrypted_key", "") if endpoint == old.get("endpoint") else ""
            if self.remove_key.isChecked():
                encrypted = ""
            if self.key.text().strip():
                encrypted = encrypt_key(self.key.text().strip(), endpoint)
            enabled = self.enabled.isChecked()
            local = urlsplit(endpoint).hostname in {"localhost", "127.0.0.1", "::1"}
            if enabled and (not self.model.text().strip() or (not encrypted and not local)):
                raise ValueError("请填写模型名称和密钥；更换地址后需要重新填写密钥。")
            self.store.set("sentence_service", {"enabled": enabled, "endpoint": endpoint,
                           "model": self.model.text().strip(), "encrypted_key": encrypted})
            self.key.clear()
            self.accept()
        except (ValueError, OSError) as error:
            self.error.setText(str(error))


class VocabularyDialog(QDialog):
    lookup_requested = Signal(str)

    def __init__(self, store: UserStore, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(f"{NAME_EN} · 生词本")
        self.resize(760, 460)
        layout = QVBoxLayout(self)
        self.summary = label("", "muted")
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["单词 / 短语", "词典释义 / 复习", "保存时间"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self.lookup)
        self.table.currentCellChanged.connect(self.show_review)
        layout.addWidget(self.table)

        self.review = QWidget()
        review_layout = QVBoxLayout(self.review)
        review_layout.setContentsMargins(0, 0, 0, 0)
        review_layout.addWidget(label("读一下原句，回想高亮部分的意思。", "muted"))
        self.review_original = QTextBrowser()
        self.review_original.setAccessibleName("复习原句")
        self.review_original.setFixedHeight(92)
        review_layout.addWidget(self.review_original)
        self.reveal_answer = QPushButton("显示释义")
        self.reveal_answer.setCheckable(True)
        self.reveal_answer.toggled.connect(self.toggle_review_answer)
        review_layout.addWidget(self.reveal_answer, 0, Qt.AlignmentFlag.AlignLeft)
        self.review_answer = label("", "definition")
        self.review_answer.setTextFormat(Qt.TextFormat.PlainText)
        review_layout.addWidget(self.review_answer)
        layout.addWidget(self.review)

        actions = QHBoxLayout()
        self.lookup_button = QPushButton("查询所选")
        self.lookup_button.clicked.connect(self.lookup)
        actions.addWidget(self.lookup_button)
        for text, callback in (("移除所选", self.remove), ("导出 JSON", self.export), ("清除全部学习数据", self.clear)):
            button = QPushButton(text)
            button.clicked.connect(callback)
            actions.addWidget(button)
        layout.addLayout(actions)
        self.reload()

    def reload(self):
        words = self.store.vocabulary()
        notes = self.store.reading_notes()
        self.rows = sorted([*words, *notes], key=lambda row: row["saved_at"], reverse=True)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        for i, row in enumerate(self.rows):
            definition = "原句复习" if "source_text" in row else row["definition"]
            for column, text in enumerate((row["term"], definition, row["saved_at"])):
                self.table.setItem(i, column, QTableWidgetItem(text))
        if self.rows:
            self.table.selectRow(0)
        self.table.blockSignals(False)
        self.table.resizeRowsToContents()
        self.summary.setText(f"{len(words)} 个义项 · {len(notes)} 条原句复习 · 数据保存在本机")
        self.show_review()

    def show_review(self, *_):
        index = self.table.currentRow()
        row = self.rows[index] if 0 <= index < len(self.rows) else {}
        has_note = "source_text" in row
        self.lookup_button.setEnabled(bool(row) and not has_note)
        self.review.setVisible(has_note)
        self.reveal_answer.setChecked(False)
        self.review_answer.hide()
        if not has_note:
            self.review_original.clear()
            self.review_answer.clear()
            return
        text = row["source_text"]
        self.review_original.setPlainText(text)
        cursor = self.review_original.textCursor()
        positions = [len(text[:offset].replace("\r\n", "\n").encode("utf-16-le")) // 2
                     for offset in (row["start"], row["end"])]
        cursor.setPosition(positions[0])
        cursor.setPosition(positions[1], QTextCursor.MoveMode.KeepAnchor)
        highlight = QTextCharFormat()
        highlight.setBackground(QColor("#cfe2ff"))
        highlight.setForeground(QColor("#174ea6"))
        cursor.mergeCharFormat(highlight)
        cursor.clearSelection()
        self.review_original.setTextCursor(cursor)
        self.review_original.ensureCursorVisible()
        self.review_answer.setText(row["definition"])
        self.review_answer.setToolTip(row["source"])

    def toggle_review_answer(self, visible):
        self.reveal_answer.setText("收起释义" if visible else "显示释义")
        self.review_answer.setVisible(visible)

    def lookup(self, *_):
        row = self.table.currentRow()
        if row >= 0 and "source_text" not in self.rows[row]:
            self.lookup_requested.emit(self.rows[row]["term"])
            self.accept()

    def remove(self):
        selected = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for index in selected:
            row = self.rows[index]
            if "source_text" in row:
                self.store.remove_reading_note(row["source_text"], row["start"], row["end"])
            else:
                self.store.remove_word(row["term"], row["sense_id"])
        self.reload()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出学习数据（含已收藏的原句）", "ribbonread-vocabulary.json", "JSON (*.json)")
        if path:
            try:
                self.store.export(Path(path))
                self.summary.setText("已导出学习数据。")
            except OSError:
                self.summary.setText("导出失败，请检查目标位置是否可写。")

    def clear(self):
        if QMessageBox.question(self, "清除学习数据", "删除全部生词、已收藏的原句与查询计数？此操作不可撤销。",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.store.delete_learning_data()
            self.reload()


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{NAME_EN} · 数据与许可")
        self.resize(600, 480)
        layout = QVBoxLayout(self)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
        text = (f"{NAME_EN} {__version__} · 划词与连贯句子阅读\n\n"
                f"WordNet 3.0：{manifest['wordnet']['headwords']:,} 词头；"
                f"{manifest['wordnet']['senses']:,} 义项。\n"
                "https://wordnet.princeton.edu/\n"
                "英文释义和例句来自同一 synset；无上下文消歧。\n\n"
                "补充学习词库：Simple English Wiktionary contributors，CC BY-SA 4.0。\n"
                "https://kaikki.org/simplewiktionary/rawdata.html\n"
                "https://simple.wiktionary.org/ （各词条历史页列出贡献者）\n"
                "变更：英语释义、例句及显式词形建立 SQLite 索引；功能词优先。\n"
                "该派生词库沿用 CC BY-SA 4.0；独立于 WordNet 和应用代码。\n\n"
                "直接英汉词义：ECDICT，2026-11-12 快照，770,238 条查询键，上游 MIT。\n"
                "https://github.com/skywind3000/ECDICT\n"
                "按完整英文词查询中文，按可识别的词性筛选；未做自动语境消歧。\n\n"
                "后备中文辅助：CC-CEDICT / MDBG，2026-11-10，CC BY-SA 4.0。\n"
                "https://www.mdbg.net/chinese/dictionary?page=cc-cedict\n"
                "变更：完整英语释义反向索引、部分动词去除 to。\n"
                "此数据索引按 CC BY-SA 4.0 提供；不保证与英文义项对齐。\n\n"
                "句子母语翻译：Argos / OPUS-MT 英译中 1.9，原模型 CC BY 4.0。\n"
                "Jörg Tiedemann、Santhosh Thottingal；模型作者说明见 models/en-zh/README.md。\n"
                "英文阅读辅助：WordNet + spaCy en_core_web_sm（MIT）。\n"
                "https://spacy.io/models/en\n"
                "默认不联网；可在设置中主动启用兼容 API 的整句翻译与学习语言解释。\n"
                "离线词典与句法分析的语义和义项仍可能有歧义。\n\n"
                "GUI：PySide6 / Qt；相关许可见发布包 licenses 目录和依赖包。\n\n")
        for filename in ("WordNet-LICENSE.txt", "Simple-English-NOTICE.txt", "WikDict-NOTICE.txt", "ECDICT-LICENSE.txt", "CC-CEDICT-HEADER.txt", "CC-BY-SA-4.0.txt"):
            path = DATA_DIR / "licenses" / filename
            if path.exists():
                text += "\n" + filename + "\n" + path.read_text(encoding="utf-8") + "\n"
        browser.setPlainText(text)
        layout.addWidget(browser)

