"""Local dictionary management; indexing runs off the GUI thread."""
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLineEdit, QListWidget, QProgressDialog, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)
from .languages import NATIVE_NAMES, language_name
from .theme import label
from .local_dictionary import dictionary_sources, import_dictionary


def dictionary_pair(item):
    return (item.get("source_language", "en"),
            item.get("target_language", "zh" if item.get("kind") == "chinese" else "en"))


class ImportJob(QThread):
    counted = Signal(int)
    done = Signal(object, str)

    def __init__(self, source, directory, kind, parent=None, source_language=None, target_language=None):
        super().__init__(parent)
        self.source, self.directory, self.kind = source, directory, kind
        self.source_language, self.target_language = source_language, target_language

    def run(self):
        def progress(count):
            if self.isInterruptionRequested():
                raise InterruptedError()
            self.counted.emit(count)
        try:
            result = import_dictionary(self.source, self.directory, kind=self.kind, progress=progress,
                                       source_language=self.source_language, target_language=self.target_language)
            if self.isInterruptionRequested():
                result = None
            self.done.emit(result, "已取消导入。" if result is None else "")
        except InterruptedError:
            self.done.emit(None, "已取消导入。")
        except Exception as error:
            detail = str(error) if isinstance(error, (ValueError, FileNotFoundError)) else "文件格式、压缩或编码暂不支持，请检查配套文件是否完整。MDX 旧版 LZO 压缩暂不支持。"
            self.done.emit(None, "导入失败：" + detail)


class DictionaryDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store, self.job = store, None
        self.setWindowTitle("离线词典")
        self.resize(560, 580)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        manage = QWidget()
        tabs.addTab(manage, "词典选择")
        manage_layout = QVBoxLayout(manage)
        direction = QFormLayout()
        self.source_language, self.target_language = QComboBox(), QComboBox()
        for code, name in NATIVE_NAMES.items():
            self.source_language.addItem(name, code)
            self.target_language.addItem(name, code)
        self.source_language.setCurrentIndex(max(0, self.source_language.findData(store.profile().target_language)))
        self.target_language.setCurrentIndex(max(0, self.target_language.findData(store.profile().native_language)))
        direction.addRow("词条语言", self.source_language)
        direction.addRow("释义语言", self.target_language)
        self.primary = QComboBox()
        direction.addRow("此方向的主词典", self.primary)
        manage_layout.addLayout(direction)
        manage_layout.addWidget(label("优先显示主词典。缺词时自动查补充词典，也可以在结果中查看其他来源。", "muted"))
        self.primary.currentIndexChanged.connect(self.select_primary)
        self.source_language.currentIndexChanged.connect(self.reload)
        self.target_language.currentIndexChanged.connect(self.reload)
        manage_layout.addWidget(label("导入词典"))
        self.list = QListWidget()
        manage_layout.addWidget(self.list)
        actions = QHBoxLayout()
        add = QPushButton("导入此语言方向的词典…")
        add.clicked.connect(lambda: self.choose("multilingual"))
        actions.addWidget(add)
        self.edit_button = QPushButton("编辑书名和版本…")
        self.edit_button.clicked.connect(self.edit_details)
        actions.addWidget(self.edit_button)
        self.toggle_button = QPushButton("停用")
        self.toggle_button.clicked.connect(self.disable)
        actions.addWidget(self.toggle_button)
        self.list.currentRowChanged.connect(self.update_actions)
        manage_layout.addLayout(actions)
        manage_layout.addWidget(label("支持未加密的 MDX 2.x（未压缩或 zlib）和 StarDict（选择 .ifo，并将 .idx、.dict 或其压缩文件放在同一目录）。导入词条正文；原版排版、音频和图片不随正文导入。", "muted"))
        self.status = label("", "muted")
        manage_layout.addWidget(self.status)
        from .dictionary_status import bundled_status, multilingual_status
        installed = QWidget()
        installed_layout = QVBoxLayout(installed)
        self.bundled = label("\n".join(f"{item['name']} · {item['headwords']:,} 词条 · " + ("已就绪" if item['ready'] else "文件缺失或损坏") for item in bundled_status()), "muted")
        installed_layout.addWidget(self.bundled)
        installed_layout.addWidget(label(multilingual_status(), "muted"))
        installed_layout.addStretch()
        tabs.addTab(installed, "内置词库")
        close = QPushButton("完成")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        self.reload()

    def reload(self, *_):
        self.items = self.store.get("local_dictionaries", [])
        source, target = self.source_language.currentData(), self.target_language.currentData()
        self.primary.blockSignals(True)
        try:
            self.primary.clear()
            editions = {item["id"]: item.get("version") for item in self.items}
            for source_id, title in self.sources(source, target):
                version = editions.get(source_id)
                self.primary.addItem(f"{title} · {version}" if version else title, source_id)
            self.primary.setCurrentIndex(self.primary.findData(self.effective_primary(source, target)))
        finally:
            self.primary.blockSignals(False)
        self.list.clear()
        for item in self.items:
            pair = dictionary_pair(item)
            state = "已停用" if not item.get("enabled", True) else (
                "主词典" if item["id"] == self.effective_primary(*pair) else "补充")
            version = item.get("version") or "版本未注明"
            self.list.addItem(f"{item['title']} · {version} · {language_name(pair[0])} → {language_name(pair[1])}"
                              f" · {item['entries']:,} 条 · {state}")
        self.update_actions()

    def sources(self, source, target):
        return dictionary_sources(self.items, source, target, self.store.get("learner_first", True))

    def effective_primary(self, source, target):
        ids = [source_id for source_id, _ in self.sources(source, target)]
        saved = self.store.get("dictionary_primary", {}).get(f"{source}-{target}")
        return saved if saved in ids else next(iter(ids), None)

    def save_primary(self, source, target, source_id):
        choices = self.store.get("dictionary_primary", {})
        choices[f"{source}-{target}"] = source_id
        self.store.set("dictionary_primary", choices)

    def select_primary(self, _index):
        if self.primary.currentData():
            self.save_primary(self.source_language.currentData(), self.target_language.currentData(),
                              self.primary.currentData())
            self.reload()

    def update_actions(self, *_):
        index = self.list.currentRow()
        valid = 0 <= index < len(self.items)
        self.toggle_button.setEnabled(valid)
        self.edit_button.setEnabled(valid)
        self.toggle_button.setText("启用" if valid and not self.items[index].get("enabled", True) else "停用")

    def disable(self):
        index = self.list.currentRow()
        if index < 0:
            return
        item = self.items[index]
        pair = dictionary_pair(item)
        previous = self.effective_primary(*pair)
        item["enabled"] = not item.get("enabled", True)
        self.store.set("local_dictionaries", self.items)
        if previous == item["id"] and not item["enabled"]:
            previous = self.effective_primary(*pair)
        self.save_primary(*pair, previous)
        self.reload()
        self.list.setCurrentRow(index)

    def edit_details(self):
        index = self.list.currentRow()
        if index < 0:
            return
        item = self.items[index]
        dialog = QDialog(self)
        dialog.setWindowTitle("词典信息")
        form = QFormLayout(dialog)
        title, version = QLineEdit(item["title"]), QLineEdit(item.get("version", ""))
        title.setMaxLength(100)
        version.setMaxLength(80)
        form.addRow("书名", title)
        form.addRow("版本（可选）", version)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            item.update(title=title.text().strip() or item["title"], version=version.text().strip())
            self.store.set("local_dictionaries", self.items)
            self.reload()
            self.list.setCurrentRow(index)

    def choose(self, kind):
        if self.job and self.job.isRunning():
            return
        source, _ = QFileDialog.getOpenFileName(self, "选择离线词库文件", "", "离线词典 (*.mdx *.ifo)")
        if not source:
            return
        self.progress = QProgressDialog("正在建立离线索引…", "取消", 0, 0, self)
        self.progress.setMinimumDuration(0)
        self.job = ImportJob(source, self.store.path.parent / "dictionaries", kind, self,
                             self.source_language.currentData() if kind == "multilingual" else None,
                             self.target_language.currentData() if kind == "multilingual" else None)
        self.progress.canceled.connect(self.job.requestInterruption)
        self.job.counted.connect(lambda count: self.progress.setLabelText(f"已索引 {count:,} 条…"))
        self.job.done.connect(self.imported)
        self.job.start()

    def imported(self, result, error):
        self.progress.close()
        if result:
            pair = dictionary_pair(result)
            self.save_primary(*pair, self.effective_primary(*pair))
            self.items.insert(0, result)
            self.store.set("local_dictionaries", self.items)
            self.reload()
            self.status.setText("已导入「" + result["title"] + "」。可在对应语言方向选为主词典。")
        else:
            self.status.setText(error)

    def done(self, result):
        if self.job and self.job.isRunning():
            self.job.requestInterruption()
            return
        super().done(result)
