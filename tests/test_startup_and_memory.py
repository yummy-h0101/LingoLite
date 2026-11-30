from pathlib import Path
import time

from lingolite.autostart import StartupRegistration, startup_command, RUN_KEY, VALUE_NAME
from lingolite.dialogs import SettingsDialog
from lingolite.dictionary_status import bundled_status
from lingolite.sentences import OfflineSentenceTranslator
from lingolite.storage import UserStore


class Key:
    def __enter__(self): return self
    def __exit__(self, *args): pass


class Registry:
    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ = 1, 2, 3, 4
    def __init__(self): self.values = {"UnrelatedApplication": "preserve"}
    def OpenKey(self, root, path, reserved, access):
        assert root == self.HKEY_CURRENT_USER and path == RUN_KEY
        return Key()
    CreateKeyEx = OpenKey
    def QueryValueEx(self, key, name):
        if name not in self.values: raise FileNotFoundError()
        return self.values[name], self.REG_SZ
    def SetValueEx(self, key, name, reserved, kind, command): self.values[name] = command
    def DeleteValue(self, key, name):
        if name not in self.values: raise FileNotFoundError()
        del self.values[name]


def test_logon_registration_enable_disable_uses_only_app_value(tmp_path):
    registry = Registry()
    registration = StartupRegistration(tmp_path, registry=registry, command='"F:\\应用 目录\\LingoLite.exe" --autostart')
    assert not registration.is_enabled()
    registration.set_enabled(True)
    assert registration.is_enabled() and "--autostart" in registry.values[VALUE_NAME]
    registration.set_enabled(False)
    registration.set_enabled(False)
    assert not registration.is_enabled() and registry.values == {"UnrelatedApplication": "preserve"}


def test_logon_command_handles_spaces_and_keeps_data_directory(tmp_path):
    executable = tmp_path / "程序 目录" / "LingoLite.exe"
    data = tmp_path / "数据 目录"
    command = startup_command(data, frozen=True, executable=executable)
    assert command.startswith('"' + str(executable.resolve()) + '"')
    assert '--autostart --data-dir "' + str(data.resolve()) + '"' in command
    source = startup_command(data, frozen=False, executable=tmp_path / "python.exe", root=tmp_path)
    assert "start_lingolite.pyw" in source and "--data-dir" in source


def test_startup_setting_is_saved_only_when_user_applies(app, tmp_path):
    class Startup:
        enabled = False
        def is_enabled(self): return self.enabled
        def set_enabled(self, value): self.enabled = value
    store = UserStore(tmp_path / "user.sqlite3")
    startup = Startup()
    dialog = SettingsDialog(store, lambda key: None, startup=startup)
    dialog.autostart.setChecked(True)
    assert not startup.enabled
    dialog.apply()
    assert startup.enabled
    dialog = SettingsDialog(store, lambda key: None, startup=startup)
    assert dialog.autostart.isChecked()
    dialog.autostart.setChecked(False)
    dialog.apply()
    assert not startup.enabled
    store.close()


def test_model_release_is_nonblocking_and_only_after_idle():
    class Engine:
        released = False
        def unload_model(self, to_cpu):
            assert to_cpu is False
            self.released = True
    translator = OfflineSentenceTranslator()
    engine = Engine()
    translator._loaded["zh"] = (engine, object(), "")
    translator.last_used = 100
    assert not translator.release_if_idle(now=110)
    translator._engine_lock.acquire()
    assert not translator.release_if_idle(now=300)
    translator._engine_lock.release()
    assert translator.release_if_idle(now=300) and engine.released and not translator._loaded
    assert not translator.release_if_idle(now=400)


def test_all_bundled_dictionaries_are_deployed_and_queryable():
    dictionaries = bundled_status()
    assert len(dictionaries) == 3 and all(item["ready"] for item in dictionaries)
    assert sum(item["headwords"] for item in dictionaries) > 900000  # Counts have overlap; not a unique-vocabulary claim.


def test_offline_service_factory_does_not_import_tls_or_create_network_client(tmp_path):
    import subprocess,sys
    code = "from lingolite.app import sentence_service_from_store; import sys; S=type('S',(),{'get':lambda self,k,d=None: True if k=='offline_only' else {'enabled':True}}); assert sentence_service_from_store(S()) is None; assert 'ssl' not in sys.modules"
    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=10)
    assert completed.returncode == 0, completed.stderr
