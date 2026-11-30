"""Shared visual tokens; views contain no platform-material calls."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPalette
from PySide6.QtWidgets import QApplication, QLabel

POS = {"n": "noun", "v": "verb", "a": "adjective", "r": "adverb", "prep": "preposition",
       "pron": "pronoun", "det": "determiner", "conj": "conjunction", "contraction": "contraction",
       "intj": "interjection", "phrase": "phrase", "abbrev": "abbreviation", "name": "proper noun"}
PANEL_WIDTH = 308
PANEL_RADIUS = 26


def label(text="", name="", wrap=True):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def icon():
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#5073dc"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(3, 3, 58, 58, 17, 17)
    font = painter.font()
    font.setFamily("Segoe UI")
    font.setPixelSize(40)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor("white"))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "L")
    painter.end()
    return QIcon(pixmap)


def apply_theme(app: QApplication, mode="system", transparency=None):
    if transparency is not None or app.property("lingolite_transparency") is None:
        app.setProperty("lingolite_transparency", max(10, min(50, int(35 if transparency is None else transparency))))
    dark = mode == "dark" or (mode == "system" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    app.setProperty("lingolite_dark", dark)
    bg, text, muted, edge, surface, accent = (
        ("#202530", "#f1f4fa", "#aeb8cc", "#424b5d", "#2c3443", "#adbeff") if dark else
        ("#f7f9fc", "#1e2b40", "#69788e", "#dbe2ee", "#edf2fa", "#3e60c4"))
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
        QLabel#word {{ font-size: 20px; font-weight: 600; }}
        QLabel#definition {{ font-size: 16px; }}
        QLabel#example {{ font-size: 12px; color: {muted}; }}
        QLabel#pronunciation {{ font-family: 'Segoe UI', 'Arial', 'Microsoft YaHei UI'; font-size: 13px; color: {muted}; }}
        QLabel#muted, QLabel#source, QLabel#caption {{ font-size: 11px; color: {muted}; }}
        QLabel#hint {{ font-size: 12px; color: {muted}; padding: 5px 0px; }}
        QPushButton {{ border: 1px solid {edge}; border-radius: 7px; padding: 6px 9px; background: {surface}; }}
        QPushButton:hover, QPushButton:checked {{ color: {accent}; background: {surface}; }}
        QPushButton#primary {{ background: {accent}; color: {bg}; font-weight: 600; border: none; }}
        QPushButton#tool {{ border: none; padding: 0px; border-radius: 12px; font-size: 15px; background: transparent; }}
        QPushButton#tool:hover {{ background: rgba(150,170,200,35); }}
        QPushButton#view {{ border: none; padding: 4px 9px; border-radius: 12px; font-size: 11px; color: {muted}; background: transparent; }}
        QPushButton#view:checked {{ background: rgba(150,170,200,30); color: {accent}; }}
        QWidget#footerControls {{ background: transparent; }}
        QFrame#inlineGloss {{ background: rgba(150,170,200,25); border: none; border-radius: 16px; }}
        QLabel#glossTerm {{ font-size: 14px; font-weight: 600; }}
        QLabel#glossDefinition {{ font-size: 13px; }}
        QPushButton:disabled {{ color: {muted}; }}
        QLineEdit, QComboBox {{ border: 1px solid {edge}; border-radius: 7px; padding: 6px; }}
        QLineEdit:focus {{ border-color: {accent}; }}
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

