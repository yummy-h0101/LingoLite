"""Current-user Windows logon startup. Writes only this application's Run value."""
from pathlib import Path
import subprocess
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "LingoLite"


def startup_command(data_dir, *, frozen=None, executable=None, root=None):
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    executable = Path(executable or sys.executable).resolve()
    if frozen:
        arguments = [str(executable)]
    else:
        root = Path(root or Path(__file__).resolve().parents[1]).resolve()
        windowless = executable.with_name("pythonw.exe")
        interpreter = windowless if windowless.is_file() else executable
        arguments = [str(interpreter), str(root / "start_lingolite.pyw")]
    arguments += ["--autostart", "--data-dir", str(Path(data_dir).resolve())]
    command = subprocess.list2cmdline(arguments)
    if len(command) > 260:
        raise ValueError("程序或数据路径太长，无法加入 Windows 开机启动，请使用较短的安装目录。")
    return command


class StartupRegistration:
    def __init__(self, data_dir, registry=None, command=None):
        if registry is None and sys.platform == "win32":
            import winreg
            registry = winreg
        self.registry = registry
        self.data_dir = Path(data_dir)
        self._command = command

    def is_enabled(self):
        if self.registry is None:
            return False
        reg = self.registry
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as key:
                return bool(reg.QueryValueEx(key, VALUE_NAME)[0])
        except FileNotFoundError:
            return False

    def set_enabled(self, enabled):
        if self.registry is None:
            raise OSError("开机自启动目前仅支持 Windows。")
        reg = self.registry
        if enabled:
            command = self._command or startup_command(self.data_dir)
            with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
                reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, command)
        else:
            try:
                with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
                    reg.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass
