"""Stage an English-reading build, then compile the per-user installer with Inno Setup."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import tomllib


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ASSET = "LingoLite-Source-and-Licenses.zip"
RELEASES = "https://github.com/yummy-h0101/LingoLite/releases"
DISPLAY_NAME = "读见 · RibbonRead"
EXCLUDED = {
    "userdata", "user.sqlite3", "startup-error.txt", "lingolite.lock", "自检报告.json",
    "__pycache__", ".env", "multilingual.sqlite3", "multilingual-manifest.json",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, required=True, help="PyInstaller output containing LingoLite.exe")
    parser.add_argument("--licenses", type=Path, required=True, help="Matching public runtime license directory")
    parser.add_argument("--iscc", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    def exclude(directory, names):
        return {name for name in names if name.casefold() in EXCLUDED
                or (Path(directory) / name).is_symlink()}

    with TemporaryDirectory(dir=output, prefix="setup-stage-") as temporary:
        stage = Path(temporary)
        shutil.copy2(args.runtime / "LingoLite.exe", stage)
        shutil.copytree(args.runtime / "_internal", stage / "_internal", ignore=exclude)
        shutil.copytree(args.licenses, stage / "Licenses", ignore=exclude)
        shutil.copytree(ROOT / "models/en-zh", stage / "models/en-zh", ignore=exclude)
        shutil.copy2(ROOT / "LICENSE", stage / "Licenses/LingoLite-MIT.txt")
        shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", stage / "Licenses/THIRD_PARTY_NOTICES.md")
        shutil.copy2(ROOT / "lingolite/data/licenses/THIRD_PARTY_NOTICES.md",
                     stage / "_internal/lingolite/data/licenses/THIRD_PARTY_NOTICES.md")
        (stage / "english-trial.flag").touch()
        (stage / "Licenses/源码与组件说明.txt").write_text(
            "Qt/PySide6 以独立共享库方式提供，可用接口兼容的版本替换。\n"
            f"应用、词典输入与 Qt/PySide6 对应源码见 {SOURCE_ASSET}。\n"
            f"{RELEASES}/download/v{version}/{SOURCE_ASSET}\n"
            "词典和第三方组件许可见本目录，英译中模型许可见 models/en-zh。\n",
            encoding="utf-8-sig",
        )
        (stage / "开始使用.txt").write_text(
            f"{DISPLAY_NAME} {version} · Windows 10/11 x64 英文阅读试用版\n\n"
            f"在开始菜单打开 {DISPLAY_NAME}，即可在支持的应用里选中英文。\n"
            "如果浮窗没有出现，按 Ctrl+Alt+E，或通过托盘菜单手动输入。\n"
            "原句中可以点词查义、拖选短语，或切到中文译文。按 Ctrl+S 可收藏当前释义。\n"
            "试用版含英英、英汉查词和英译中离线模型。其他语言可使用完整多语言版。\n"
            "使用 Windows 的「已安装的应用」卸载。学习记录保存在本机用户目录。\n"
            f"下载和反馈：{RELEASES}\n",
            encoding="utf-8-sig",
        )
        (stage / "运行自检.cmd").write_text(
            '@echo off\nchcp 65001 >nul\n'
            'start "" /wait "%~dp0LingoLite.exe" --portable-check "%TEMP%\\LingoLite-self-check.json"\n'
            'echo RibbonRead self-check report: %TEMP%\\LingoLite-self-check.json\npause\n',
            encoding="utf-8",
        )
        subprocess.run([str(args.iscc.resolve()), "/Qp", f"/DStageDir={stage}", f"/DBuildVersion={version}",
                        f"/O{output}", str(ROOT / "packaging/lingolite-setup.iss")], check=True)


if __name__ == "__main__":
    main()
