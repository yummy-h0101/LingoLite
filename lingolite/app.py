from __future__ import annotations

import argparse
import json
import sys
import time
import hashlib
from functools import partial
from pathlib import Path

from .brand import NAME_EN, STORAGE_NAME


def sentence_service_from_store(store):
    # Offline startup does not construct a network client or load Python TLS.
    if store.get("offline_only", True) or not store.get("sentence_service", {}).get("enabled", False):
        return None
    from .providers import SentenceService, SentenceServiceConfig
    return SentenceService(SentenceServiceConfig.from_store(store))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=f"{NAME_EN} · 划词阅读助手")
    parser.add_argument("--lookup", help="Look up text in the GUI")
    parser.add_argument("--cli", metavar="TEXT", help="Offline JSON lookup without importing Qt")
    parser.add_argument("--data-dir", type=Path, help="User data directory (not the dictionary directory)")
    parser.add_argument("--smoke-test", type=Path, help="Render a popup PNG and exit; no hotkey or tray")
    parser.add_argument("--windowed", action="store_true", help="Use a regular taskbar window for GUI testing")
    parser.add_argument("--autostart", action="store_true", help="Start quietly in the tray after Windows logon")
    parser.add_argument("--sentence-view", choices=("native", "learning", "english", "structure", "chunks"), default=None)
    parser.add_argument("--native-lang", default="zh", help="Native language for CLI / screenshot tests")
    parser.add_argument("--learning-lang", choices=("zh", "ja", "de", "en"), default="en")
    parser.add_argument("--diagnostics", type=Path, help="Write aggregate native test counters; no selected text")
    parser.add_argument("--exit-after-ms", type=int, help="Bounded local native smoke test")
    args = parser.parse_args(argv)
    from .dictionary import OfflineDictionary
    from .models import FragmentTranslation, LookupResult
    from .sentences import LookupService, OfflineSentenceTranslator, PROJECT_MODELS, SentenceRequest
    if args.cli is not None:
        from dataclasses import asdict
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        try:
            from .local_dictionary import LocalDictionary
            result = LookupService(dictionary=LocalDictionary(Path("dictionaries"))).lookup(
                args.cli, args.native_lang, args.sentence_view or "native", args.learning_lang)
            print(json.dumps(asdict(result), ensure_ascii=False, default=list, indent=2))
            return 0 if result.entries or result.translation or result.reading_guide else 1
        except Exception as error:
            print(str(error), file=sys.stderr)
            return 2

    started = time.perf_counter()
    from PySide6.QtCore import QLockFile, QObject, QRunnable, QStandardPaths, QThreadPool, QTimer, Signal, Qt
    from PySide6.QtGui import QFont, QAction, QCursor
    from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from .storage import UserStore
    from .theme import tray_icon
    from .ui import Popup, SettingsDialog, VocabularyDialog, apply_theme, icon
    from .windows import AccessibleSelectionCapture, ClipboardAPI, ManualSelectionCapture, NativeHotkey, WindowsSelectionCapture, prewarm_accessibility
    from .selection import SelectionMonitor, SelectionIntent, is_supported_selection
    from .paths import portable_user_directory

    app = QApplication([sys.argv[0]])
    app.setApplicationName(STORAGE_NAME)
    app.setOrganizationName(STORAGE_NAME)
    app.setApplicationDisplayName(NAME_EN)
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(icon(app.styleHints().colorScheme() == Qt.ColorScheme.Dark))
    data_dir = args.data_dir or portable_user_directory() or Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    server_name = "lingolite-" + hashlib.sha256(str(data_dir.resolve()).casefold().encode()).hexdigest()[:24]
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(data_dir / "lingolite.lock"))
        if not lock.tryLock(100):
            if args.autostart:
                return 0
            client = QLocalSocket()
            client.connectToServer(server_name)
            if client.waitForConnected(500):
                client.write(b"show")
                client.waitForBytesWritten(300)
                client.disconnectFromServer()
                return 0
            QMessageBox.information(None, NAME_EN, f"此数据目录已有 {NAME_EN} 实例运行。请从托盘打开。")
            return 1
        store = UserStore(data_dir / "user.sqlite3")
    except Exception:
        QMessageBox.critical(None, NAME_EN, "无法创建用户数据库，请检查数据目录权限或使用 --data-dir。")
        return 2
    apply_theme(app, store.get("theme", "system"), store.get("transparency", 35))
    app.styleHints().colorSchemeChanged.connect(lambda *_: apply_theme(app, store.get("theme", "system")))
    from .local_dictionary import LocalDictionary
    dictionary = LocalDictionary(data_dir / "dictionaries", store.get("local_dictionaries", []),
                                 learner_first=store.get("learner_first", True),
                                 primary_sources=store.get("dictionary_primary", {}))
    popup = Popup(store, dictionary)
    if args.windowed:
        from PySide6.QtCore import Qt
        popup.setWindowFlags(Qt.WindowType.Window)
        popup.pin.setChecked(True)
    sentence_service = sentence_service_from_store(store)
    provider = LookupService(dictionary=dictionary, translator=OfflineSentenceTranslator((data_dir / "models", PROJECT_MODELS)),
                             sentence_service=sentence_service)
    pool = QThreadPool()
    pool.setMaxThreadCount(1)
    dictionary_pool = QThreadPool()
    dictionary_pool.setMaxThreadCount(1)
    model_idle_timer = QTimer(app)
    model_idle_timer.setInterval(30000)
    model_idle_timer.timeout.connect(lambda: provider.translator.release_if_idle() if not pool.activeThreadCount() else None)
    model_idle_timer.start()

    class Signals(QObject):
        prepared = Signal(int, object)
        done = Signal(int, object)
        fragments = Signal(int, object)

    class FragmentJob(QRunnable):
        def __init__(self, ticket, result, spans, target, signals):
            super().__init__()
            self.ticket, self.result, self.spans = ticket, result, spans
            self.target, self.signals = target, signals

        def run(self):
            results = []
            for start, end in self.spans:
                text = self.result.source_text[start:end]
                try:
                    translated = provider.translate_fragment_result(text, self.result.source_language, self.target,
                                                                   self.result.source_text, (start, end))
                except Exception:
                    translated = FragmentTranslation("离线片段翻译失败，请检查本地模型。")
                results.append(((start, end), translated))
            self.signals.fragments.emit(self.ticket, results)

    class LookupJob(QRunnable):
        def __init__(self, ticket, text, operation, completed):
            super().__init__()
            self.ticket, self.text = ticket, text
            self.operation, self.completed = operation, completed

        def run(self):
            try:
                result = self.operation()
            except Exception:
                result = LookupResult(self.text, message="离线引擎读取失败，请检查词库、模型包或安装依赖。")
            self.completed.emit(self.ticket, result)

    class Controller(QObject):
        def __init__(self):
            super().__init__()
            self.ticket = 0
            self.fragment_ticket = 0
            self.notice = ""
            self.signals = Signals()
            self.signals.prepared.connect(self.prepared)
            self.signals.done.connect(self.receive)
            self.hotkey = None
            self.monitor = None
            self.intent = SelectionIntent()
            self.last_selection = None
            self.dialog_open = False
            self.diagnostics = {"auto_gestures": 0, "accessibility_events": 0, "automatic_results": 0,
                                "word_results": 0, "sentence_results": 0, "translation_results": 0,
                                "capture_attempts": 0, "empty_captures": 0, "clipboard_results": 0,
                                "pdf_direct_results": 0, "automatic_rendered": 0, "dismissals": 0,
                                "fragment_results": 0, "external_dismissals": 0}
            self.auto_timer = QTimer(self)
            self.auto_timer.setSingleShot(True)
            self.auto_timer.timeout.connect(self.auto_capture)
            self.escape_timer = QTimer(self)
            self.escape_timer.setInterval(20)
            self.escape_timer.setTimerType(Qt.TimerType.PreciseTimer)
            self.escape_timer.timeout.connect(self.poll_external_escape)
            self.escape_target = None
            self.clipboard_window = QWidget()
            if sys.platform == "win32" and not args.smoke_test:
                self.capture = AccessibleSelectionCapture(
                    WindowsSelectionCapture(ClipboardAPI(int(self.clipboard_window.winId()))))
                prewarm_accessibility()
                try:
                    self.hotkey = NativeHotkey(app, self.trigger)
                    self.hotkey.configure(store.get("hotkey", "Ctrl+Alt+E"))
                except (OSError, ValueError) as error:
                    popup.status.setText(str(error) + " 可使用手动输入。")
                    popup.status.show()
                try:
                    self.monitor = SelectionMonitor()
                    self.monitor.enabled = store.get("automatic_selection", True)
                    self.monitor.selected.connect(self.schedule_selection, Qt.ConnectionType.QueuedConnection)
                    self.monitor.accessibility_selection.connect(self.schedule_accessibility, Qt.ConnectionType.QueuedConnection)
                    self.monitor.clicked_outside.connect(self.clicked_outside, Qt.ConnectionType.QueuedConnection)
                    self.monitor.clicked_inside.connect(self.cancel_selection, Qt.ConnectionType.QueuedConnection)
                    self.monitor.start()
                except OSError as error:
                    popup.status.setText(str(error))
                    popup.status.show()
            else:
                self.capture = ManualSelectionCapture()

        def report(self):
            if args.diagnostics:
                args.diagnostics.parent.mkdir(parents=True, exist_ok=True)
                data = dict(self.diagnostics, mouse_hook=bool(self.monitor and self.monitor.mouse_hook),
                            selection_hook=bool(self.monitor and self.monitor.accessibility_hook),
                            panel_width=popup.width(), panel_height=popup.height(), material=popup._material,
                            autostart=args.autostart, popup_visible=popup.isVisible(),
                            sentence_model_loaded=bool(provider.translator._loaded),
                            heavy_modules_loaded=[name for name in ("ctranslate2", "sentencepiece", "spacy", "en_core_web_sm") if name in sys.modules])
                args.diagnostics.write_text(json.dumps(data, indent=2), encoding="utf-8")

        def lookup(self, text, notice="", view=None, origin=None, automatic=False):
            self.ticket += 1
            self.fragment_ticket += 1
            self.lookup_origin = time.monotonic() if origin is None else origin
            self.lookup_automatic = automatic
            self.notice = notice
            pool.clear()  # Drop queued lookups; in-flight results are rejected by ticket.
            dictionary_pool.clear()
            mode = view or store.get("sentence_view", "structure")
            popup.loading(text, view="structure" if mode in {"structure", "chunks"} else view)
            profile = store.profile()
            prepare = partial(provider.prepare_lookup, text, profile.native_language, mode, profile.target_language)
            dictionary_pool.start(LookupJob(self.ticket, text, prepare, self.signals.prepared))

        def prepared(self, ticket, result):
            if ticket != self.ticket:
                return
            if isinstance(result, SentenceRequest):
                analyze = partial(provider.lookup_sentence, result)
                pool.start(LookupJob(ticket, result.text, analyze, self.signals.done))
            else:
                self.receive(ticket, result)

        def invalidate(self):
            self.ticket += 1
            self.fragment_ticket += 1
            pool.clear()
            dictionary_pool.clear()
            self.last_selection = None

        def dismissed(self):
            self.escape_timer.stop()
            self.escape_target = None
            self.cancel_selection()
            self.invalidate()
            self.diagnostics["dismissals"] += 1
            self.report()

        def cancel_selection(self):
            self.intent.cancel()
            self.auto_timer.stop()

        def watch_external_escape(self, target):
            if not target or not popup.isVisible():
                return
            self.escape_target = target
            api = self.capture.clipboard.api
            self.escape_down = bool(api.user.GetAsyncKeyState(0x1B) & 0x8000)
            self.escape_timer.start()

        def poll_external_escape(self):
            api = self.capture.clipboard.api
            if not popup.isVisible() or api.foreground() != self.escape_target:
                self.escape_timer.stop()
                return
            down = bool(api.user.GetAsyncKeyState(0x1B) & 0x8000)
            pressed = down and not self.escape_down
            self.escape_down = down
            if pressed and not self.dialog_open:
                self.diagnostics["external_dismissals"] += 1
                popup.dismiss()

        def internal_interaction(self):
            self.cancel_selection()
            if popup.structure_preview:
                self.fragment_ticket += 1
            else:
                self.invalidate()

        def receive(self, ticket, result):
            if ticket != self.ticket:
                return
            popup.set_result(result)
            self.diagnostics["last_render_ms"] = round((time.monotonic() - self.lookup_origin) * 1000, 1)
            if self.lookup_automatic:
                self.diagnostics["automatic_rendered"] += 1
                self.diagnostics["last_auto_render_ms"] = self.diagnostics["last_render_ms"]
            self.diagnostics["word_results" if result.kind == "word" else "sentence_results"] += 1
            if result.translation:
                self.diagnostics["translation_results"] += 1
            self.report()
            if self.notice:
                warning = result.message if result.translation else ""
                popup.status.setText("\n".join(filter(None, (warning, self.notice))))
                popup.status.show()
                popup.resize_to_content()
            if store.profile().store_progress and result.entries:
                try:
                    store.record_lookup(result.entries[0].headword)
                except Exception:
                    popup.status.setText("查询成功，但学习记录写入失败。")

        def trigger(self):
            self.auto_timer.stop()
            self.intent.cancel()
            if popup.isVisible():
                if not popup.focus_reading():
                    popup.dismiss()
                return
            self.capture.capture(self.captured)

        def clicked_outside(self):
            self.intent.cancel()
            self.auto_timer.stop()
            if popup.isVisible() and not popup.pin.isChecked() and not self.dialog_open:
                popup.dismiss()

        def schedule_selection(self, x, y):
            self.diagnostics["auto_gestures"] += 1
            if not self.dialog_open and self.monitor and self.monitor.enabled:
                self.intent.gesture((x, y), self.capture.clipboard.api.foreground())
                self.auto_timer.start(45)

        def schedule_accessibility(self):
            self.diagnostics["accessibility_events"] += 1
            if not self.dialog_open and self.monitor and self.monitor.enabled:
                if self.intent.accessibility(self.capture.clipboard.api.foreground()):
                    self.auto_timer.start(90)

        def auto_capture(self):
            if self.dialog_open or not self.monitor or not self.monitor.enabled:
                return
            if self.capture.pending or self.capture.clipboard.busy or self.capture.clipboard.api.user.GetAsyncKeyState(0x01) & 0x8000:
                self.auto_timer.start(20)
                return
            if self.intent.target != self.capture.clipboard.api.foreground():
                self.intent.cancel()
                return
            serial, point = self.intent.serial, self.intent.point
            self.diagnostics["capture_attempts"] += 1
            def received(text, error):
                if not text:
                    self.diagnostics["empty_captures"] += 1
                    self.diagnostics["last_capture_error"] = error
                    self.report()
                    if (not error and self.capture.last_route == "uia" and
                            self.intent.retry_empty(serial)):
                        self.auto_timer.start(65)
                if serial != self.intent.serial or not text or self.dialog_open or not is_supported_selection(text):
                    return
                digest = hashlib.blake2s(text.encode("utf-8")).digest()
                if self.last_selection == digest and popup.isVisible():
                    return
                self.last_selection = digest
                self.diagnostics["automatic_results"] += 1
                self.diagnostics["last_capture_ms"] = round((time.monotonic() - self.intent.gesture_at) * 1000, 1) if point is not None else None
                if self.capture.last_route in {"clipboard", "pdf-direct"}:
                    self.diagnostics["clipboard_results"] += 1
                if self.capture.last_route == "pdf-direct":
                    self.diagnostics["pdf_direct_results"] += 1
                self.lookup(text, error, origin=self.intent.gesture_at if point is not None else None, automatic=True)
                popup.open_near_cursor(interactive=False)
                self.watch_external_escape(self.intent.target)
                self.diagnostics["last_auto_preview_ms"] = round((time.monotonic() - self.lookup_origin) * 1000, 1)
            self.capture.capture(received, allow_clipboard=False, point=point,
                                 document_fallback=store.get("document_copy_fallback", True) and point is not None)

        def captured(self, text, error):
            popup.open_near_cursor(interactive=not bool(text))
            if text:
                self.lookup(text, error)
                self.watch_external_escape(self.capture.target)
            if error:
                popup.status.setText(error)

        def manual(self):
            popup.open_near_cursor(interactive=True)

        def sentence_view(self, view):
            text = popup.result.source_text
            if text:
                self.cancel_selection()
                self.lookup(text, view=view)

        def fragment(self, start, end):
            result = popup.result
            if result.kind != "sentence" or not 0 <= start < end <= len(result.source_text):
                return
            self.internal_interaction()
            self.fragment_started = time.monotonic()
            pool.start(FragmentJob(self.fragment_ticket, result, ((start, end),), store.profile().native_language, self.signals))

        def receive_fragments(self, ticket, results):
            if ticket == self.fragment_ticket:
                popup.show_fragment_translations(results)
                self.diagnostics["fragment_results"] += 1
                self.diagnostics["last_fragment_ms"] = round((time.monotonic() - self.fragment_started) * 1000, 1)
                self.report()

        def configure(self, value):
            if self.hotkey:
                self.hotkey.configure(value)
            else:
                raise ValueError("当前平台无法注册全局快捷键。")

        def settings(self):
            self.dialog_open = True
            self.auto_timer.stop()
            self.intent.cancel()
            self.invalidate()
            popup.hide()
            SettingsDialog(store, self.configure).exec()
            provider.sentence_service = sentence_service_from_store(store)
            dictionary.config = tuple(store.get("local_dictionaries", []))
            dictionary.learner_first = store.get("learner_first", True)
            dictionary.primary_sources = store.get("dictionary_primary", {})
            popup.trail.clear()
            popup.chinese.setChecked(store.get("chinese_assistance", store.profile().explanation_level <= 1))
            if self.monitor:
                self.monitor.enabled = store.get("automatic_selection", True)
            auto_action.blockSignals(True)
            auto_action.setChecked(store.get("automatic_selection", True))
            auto_action.blockSignals(False)
            self.dialog_open = False
            popup.open_near_cursor(interactive=True)
            if popup.result.source_text:
                self.lookup(popup.result.source_text)

        def vocabulary(self):
            self.dialog_open = True
            self.auto_timer.stop()
            popup.hide()
            dialog = VocabularyDialog(store)
            dialog.lookup_requested.connect(self.lookup)
            dialog.exec()
            self.dialog_open = False
            popup.refresh_save_actions()
            popup.open_near_cursor(interactive=True)

    controller = Controller()
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not server.listen(server_name):
        QLocalServer.removeServer(server_name)
        server.listen(server_name)

    def accept_control():
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            def read_command(socket=socket):
                command = bytes(socket.read(32)).strip()
                if command == b"show":
                    controller.manual()
                socket.disconnectFromServer()
            socket.readyRead.connect(read_command)
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                read_command()
            timeout = QTimer(socket)
            timeout.setSingleShot(True)
            timeout.timeout.connect(socket.disconnectFromServer)
            timeout.start(500)
    server.newConnection.connect(accept_control)
    popup.lookup_requested.connect(controller.lookup)
    popup.dismissed.connect(controller.dismissed)
    popup.internal_interaction.connect(controller.internal_interaction)
    popup.settings_requested.connect(controller.settings)
    popup.vocabulary_requested.connect(controller.vocabulary)
    popup.sentence_view_requested.connect(controller.sentence_view)
    popup.fragment_requested.connect(controller.fragment)
    controller.signals.fragments.connect(controller.receive_fragments)
    tray = QSystemTrayIcon(tray_icon(app), app)
    tray.setToolTip(NAME_EN)
    menu = QMenu()
    def refresh_tray_icon():
        tray.setIcon(tray_icon(app))
    app.styleHints().colorSchemeChanged.connect(refresh_tray_icon)
    menu.aboutToShow.connect(refresh_tray_icon)
    for title, callback in (("查词", controller.manual), ("生词本", controller.vocabulary),
                            ("设置", controller.settings), ("退出", app.quit)):
        action = QAction(title, menu)
        action.triggered.connect(callback)
        menu.addAction(action)
    auto_action = QAction("自动划词", menu)
    auto_action.setCheckable(True)
    auto_action.setChecked(store.get("automatic_selection", True))
    def toggle_automatic(enabled):
        store.set("automatic_selection", enabled)
        if controller.monitor:
            controller.monitor.enabled = enabled
        if not enabled:
            controller.auto_timer.stop()
    auto_action.toggled.connect(toggle_automatic)
    menu.insertAction(menu.actions()[0], auto_action)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: controller.manual() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
    has_tray = QSystemTrayIcon.isSystemTrayAvailable()
    if not args.smoke_test and has_tray:
        tray.show()
    elif not args.smoke_test:
        popup.dismissed.connect(app.quit)

    def cleanup():
        model_idle_timer.stop()
        controller.auto_timer.stop()
        controller.escape_timer.stop()
        if controller.monitor:
            controller.monitor.stop()
        if controller.hotkey:
            controller.hotkey.close()
        pool.clear()
        dictionary_pool.clear()
        dictionary_pool.waitForDone()
        pool.waitForDone()
        if hasattr(getattr(controller.capture, "clipboard", None), "api"):
            close = getattr(controller.capture.clipboard.api, "close", None)
            if close:
                close()
        tray.hide()
        server.close()
        store.close()
        lock.unlock()

    app.aboutToQuit.connect(cleanup)
    controller.report()
    if args.exit_after_ms:
        QTimer.singleShot(max(1000, min(120000, args.exit_after_ms)), app.quit)
    if args.smoke_test:
        popup.set_result(provider.lookup(args.lookup or "serendipity", args.native_lang, args.sentence_view or "native", args.learning_lang))
        popup.search.setText(args.lookup or "serendipity")
        popup.show()

        def snapshot():
            args.smoke_test.parent.mkdir(parents=True, exist_ok=True)
            popup.grab().save(str(args.smoke_test))
            metrics = {"startup_to_render_ms": round((time.perf_counter() - started) * 1000, 2),
                       "popup_width": popup.width(), "popup_height": popup.height()}
            print(json.dumps(metrics))
            app.quit()

        QTimer.singleShot(350, snapshot)
    else:
        if args.lookup or args.windowed or (not args.autostart and not store.get("welcome_seen", False)) or not has_tray:
            controller.manual()
            store.set("welcome_seen", True)
        if args.lookup:
            controller.lookup(args.lookup)
    QTimer.singleShot(0, controller.report)
    exit_code = app.exec()
    # Destroy native widgets while QApplication still exists. In particular the
    # tray keeps a non-owning menu pointer; interpreter teardown order is unsafe.
    tray.setContextMenu(None)
    for obj in (tray, menu, popup, controller.clipboard_window, server, controller, model_idle_timer):
        obj.deleteLater()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

