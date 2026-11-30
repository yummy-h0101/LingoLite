"""Render genuine Qt widgets, not a mockup. Uses only disposable user data."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from lingolite.dictionary import OfflineDictionary
from lingolite.storage import UserStore
from lingolite.ui import Popup, apply_theme
from lingolite.sentences import LookupService

app = QApplication([])
app.setFont(QFont("Segoe UI", 10))
output = ROOT / "artifacts"
output.mkdir(exist_ok=True)
store = UserStore(output / "preview-user/user.sqlite3")
popup = Popup(store)
popup.pin.setChecked(True)
popup.set_result(OfflineDictionary().lookup("curious"))
popup.search.setText("curious")
popup.sense_combo.setCurrentIndex(1)
popup.show()
for mode in ("light", "dark"):
    apply_theme(app, mode)
    app.processEvents()
    popup.resize_to_content()
    app.processEvents()
    popup.grab().save(str(output / f"v02-word-{mode}.png"))
apply_theme(app, "light")
service = LookupService()
for view in ("native", "english"):
    popup.set_result(service.lookup("Although it was raining, she went for a walk.", sentence_view=view))
    app.processEvents()
    popup.resize_to_content()
    app.processEvents()
    popup.grab().save(str(output / f"v02-sentence-{view}.png"))
popup.hide()
store.close()
print("Rendered v02 word and sentence previews (Qt content; OS backdrop is composited separately).")

