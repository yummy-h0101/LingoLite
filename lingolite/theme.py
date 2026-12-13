"""Shared visual tokens; views contain no platform-material calls."""
from pathlib import Path
import sys

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QIcon, QMovie, QPalette
from PySide6.QtWidgets import QApplication, QLabel

POS = {"n": "noun", "v": "verb", "a": "adjective", "r": "adverb", "prep": "preposition",
       "pron": "pronoun", "det": "determiner", "conj": "conjunction", "contraction": "contraction",
       "intj": "interjection", "phrase": "phrase", "abbrev": "abbreviation", "name": "proper noun"}
PANEL_WIDTH = 308
PANEL_RADIUS = 26
ASSETS = Path(__file__).resolve().with_name("assets")


def label(text="", name="", wrap=True):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def icon(dark=False):
    filename = "app-dark.ico" if dark else "app.ico"
    return QIcon(str(ASSETS / filename))


class SelectionMark(QLabel):
    def __init__(self, size, animate=False):
        super().__init__()
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dark = bool(QApplication.instance().property("lingolite_dark"))
        self.show_static()
        if animate:
            filename = "selection-motion-dark.gif" if self.dark else "selection-motion.gif"
            motion = QMovie(str(ASSETS / filename), parent=self)
            if motion.isValid():
                motion.setScaledSize(self.size())
                self.setMovie(motion)
                motion.finished.connect(self.show_static)
                motion.start()

    def show_static(self):
        self.setPixmap(inline_selection_icon(self.dark).pixmap(self.size(), self.devicePixelRatioF()))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "dark"):
            dark = bool(QApplication.instance().property("lingolite_dark"))
            if dark != self.dark:
                self.dark = dark
                if self.movie() is not None:
                    self.movie().stop()
                self.show_static()


def inline_selection_icon(dark):
    filename = "inline-mark-dark.svg" if dark else "inline-mark-light.svg"
    return QIcon(str(ASSETS / filename))


def tray_icon(app: QApplication):
    light_shell = app.styleHints().colorScheme() != Qt.ColorScheme.Dark
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                light_shell = bool(winreg.QueryValueEx(key, "SystemUsesLightTheme")[0])
        except OSError:
            pass
    filename = "tray-light.ico" if light_shell else "tray-dark.ico"
    tray = QIcon(str(ASSETS / filename))
    return icon(not light_shell) if tray.isNull() else tray


def apply_theme(app: QApplication, mode="system", transparency=None):
    if transparency is not None or app.property("lingolite_transparency") is None:
        app.setProperty("lingolite_transparency", max(10, min(50, int(35 if transparency is None else transparency))))
    dark = mode == "dark" or (mode == "system" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    app.setProperty("lingolite_dark", dark)
    app.setWindowIcon(icon(dark))
    bg, text, muted, edge, surface, accent, active, gloss, gloss_edge, section, primary, primary_text = (
        ("#111d30", "#f1f6ff", "#a6b8d2", "#344865", "#1e2d47", "#a4cbff", "#25436e", "#143437", "#28645f",
         "#a4cbff", "#82baff", "#102445") if dark else
        ("#f7faff", "#142544", "#536683", "#cfddf2", "#eaf2ff", "#154dae", "#dceaff", "#e8f8f3", "#a8ddce",
         "#1245a9", "#164db9", "#ffffff"))
    app.setStyle("Fusion")
    palette = QPalette()
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
        for role, color in ((QPalette.ColorRole.Window, bg), (QPalette.ColorRole.Base, bg),
                            (QPalette.ColorRole.AlternateBase, surface), (QPalette.ColorRole.Button, surface),
                            (QPalette.ColorRole.Text, text), (QPalette.ColorRole.WindowText, text),
                            (QPalette.ColorRole.ButtonText, text), (QPalette.ColorRole.Highlight, surface),
                            (QPalette.ColorRole.HighlightedText, accent), (QPalette.ColorRole.ToolTipBase, bg),
                            (QPalette.ColorRole.ToolTipText, text)):
            palette.setColor(group, role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QWidget {{ font-family: 'Segoe UI', 'Microsoft YaHei UI'; font-size: 13px; color: {text}; background: {bg}; }}
        QFrame#popup, QWidget#readingContent, QWidget#searchBar, QWidget#sentenceSwitch,
        QScrollArea#readingScroll, QScrollArea#readingScroll > QWidget, QLabel {{ background: transparent; }}
        QFrame#popup {{ border: none; }}
        QLabel#word {{ font-size: 20px; font-weight: 700; }}
        QLabel#definition {{ font-size: 16px; }}
        QLabel#settingsTitle {{ font-size: 22px; font-weight: 700; }}
        QLabel#settingsSection {{ color: {section}; font-size: 13px; font-weight: 700; padding-top: 4px; }}
        QFrame#settingsBrand {{ background: {surface}; border: 1px solid {edge}; border-radius: 17px; }}
        QLabel#example {{ font-size: 12px; color: {muted}; }}
        QLabel#pronunciation {{ font-family: 'Segoe UI', 'Arial', 'Microsoft YaHei UI'; font-size: 13px; color: {muted}; }}
        QLabel#muted, QLabel#source, QLabel#caption {{ font-size: 11px; color: {muted}; }}
        QLabel#hint {{ font-size: 12px; color: {muted}; padding: 5px 0px; }}
        QPushButton {{ border: 1px solid {edge}; border-radius: 7px; padding: 6px 9px; background: {surface}; }}
        QPushButton:hover, QPushButton:checked {{ color: {accent}; background: {surface}; }}
        QPushButton#primary {{ background: {primary}; color: {primary_text}; font-weight: 700; border: none; padding: 8px 14px; }}
        QPushButton#tool {{ border: none; padding: 0px; border-radius: 12px; font-size: 15px;
            font-family: 'Segoe UI Symbol', 'Segoe UI', 'Microsoft YaHei UI'; background: transparent; }}
        QPushButton#tool:hover, QPushButton#tool:checked {{ background: {active}; color: {accent}; }}
        QPushButton#view {{ border: none; padding: 4px 9px; border-radius: 12px; font-size: 11px; color: {muted}; background: transparent; }}
        QPushButton#view:hover, QPushButton#view:checked {{ background: {active}; color: {accent}; }}
        QPushButton:focus, QPushButton#primary:focus, QPushButton#tool:focus, QPushButton#view:focus {{
            border: 1px solid {accent}; }}
        QPushButton#primary:focus {{ border-color: {primary_text}; }}
        QWidget#footerControls {{ background: transparent; }}
        QFrame#inlineGloss {{ background: {gloss}; border: 1px solid {gloss_edge}; border-radius: 13px; }}
        QLabel#glossTerm {{ font-size: 15px; font-weight: 700; }}
        QLabel#glossDefinition {{ font-size: 13px; }}
        QPushButton:disabled {{ color: {muted}; }}
        QLineEdit, QComboBox {{ border: 1px solid {edge}; border-radius: 7px; padding: 6px; }}
        QLineEdit:focus, QComboBox:focus {{ border-color: {accent}; }}
        QComboBox QAbstractItemView {{ background: {bg}; color: {text}; border: 1px solid {edge};
            selection-background-color: {surface}; selection-color: {accent}; outline: none; }}
        QComboBox QAbstractItemView::item:selected {{ background: {surface}; color: {accent}; }}
        QScrollArea, QTextBrowser {{ border: none; }}
        QScrollBar:vertical {{ width: 5px; background: transparent; }}
        QScrollBar::handle:vertical {{ background: {edge}; border-radius: 2px; min-height: 24px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        QMenu {{ background: {bg}; border: none; border-radius: 14px; padding: 7px; }}
        QMenu::item {{ padding: 7px 18px; border-radius: 9px; }}
        QMenu::item:selected {{ background: {surface}; color: {accent}; }}
        QTableWidget {{ border: 1px solid {edge}; gridline-color: {edge}; }}
        QHeaderView::section {{ background: {surface}; padding: 6px; border: none; }}
        QToolTip {{ color: {text}; background: {bg}; border: none; border-radius: 10px; padding: 6px; }}
    """)
    for window in app.topLevelWidgets():
        window.update()

