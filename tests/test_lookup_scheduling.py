import subprocess
import sys
import textwrap


def test_new_word_renders_while_previous_sentence_is_still_running(tmp_path):
    script = textwrap.dedent("""
        import sys
        from threading import Event
        from PySide6.QtCore import QTimer
        from lingolite import app, panel, selection, sentences, windows
        from lingolite.models import ReadingGuide

        sentence = "Although the current version works, it draws too much current."
        parser_running, parser_release, parser_finished = Event(), Event(), Event()
        rendered = []
        original_init = panel.Popup.__init__
        original_set_result = panel.Popup.set_result

        def disable_native_input(*args):
            raise OSError("Disabled in offscreen test")

        windows.ClipboardAPI = lambda hwnd: None
        windows.NativeHotkey = selection.SelectionMonitor = disable_native_input
        windows.prewarm_accessibility = lambda: None

        def blocked_structure(self, text):
            parser_running.set()
            parser_release.wait(2)
            parser_finished.set()
            return ReadingGuide()

        def schedule_word_lookup(self, *args):
            original_init(self, *args)

            def lookup_when_parser_is_running():
                if not parser_running.is_set():
                    QTimer.singleShot(10, lookup_when_parser_is_running)
                    return
                self.search.setText("curious")
                self.go.click()

            QTimer.singleShot(40, lookup_when_parser_is_running)

        def show_result(self, result):
            rendered.append((result.source_text, parser_finished.is_set()))
            if result.source_text == "curious":
                parser_release.set()
            original_set_result(self, result)

        sentences.DictionaryReadingGuide.structure = blocked_structure
        panel.Popup.__init__ = schedule_word_lookup
        panel.Popup.set_result = show_result
        assert app.main(["--lookup", sentence, "--windowed", "--exit-after-ms", "3500",
                         "--data-dir", sys.argv[1]]) == 0
        assert parser_finished.is_set()
        assert rendered == [("curious", False)], rendered
    """)
    completed = subprocess.run([sys.executable, "-c", script, str(tmp_path)], capture_output=True, timeout=12)
    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")

