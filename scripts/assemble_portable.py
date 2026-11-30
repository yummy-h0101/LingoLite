"""Assemble only explicitly selected public runtime/source files; no user databases."""
from __future__ import annotations

import importlib.metadata
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "dist/windows-v037-build/LingoLite"
SOURCE_BUNDLE = ROOT / "dist/windows-v037-source-build/LingoLite-Source"


def copy(source: Path, target: Path):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def main():
    if not (BUNDLE / "LingoLite.exe").is_file():
        raise SystemExit("Build the standalone executable first.")
    if (BUNDLE / "UserData").exists():
        raise SystemExit("Refusing to package a bundle that contains user data.")
    SOURCE_BUNDLE.mkdir(parents=True, exist_ok=True)
    model = ROOT / "models/en-zh"
    for file in model.rglob("*"):
        if file.is_file():
            copy(file, BUNDLE / "models/en-zh" / file.relative_to(model))
    copy(ROOT / "models/manifest.json", BUNDLE / "models/manifest.json")
    (BUNDLE / "portable.flag").write_text("Store settings and vocabulary in UserData beside the EXE.\n", encoding="utf-8")
    (BUNDLE / "开始使用.txt").write_text("""LingoLite 0.3.7 · Windows 10/11 64位免安装测试版

1. 先把整个压缩包解压到一个文件夹。
2. 双击 LingoLite.exe 即可运行，不需要 Python，不需要 pip。默认仅离线使用，不调用联网模型。
3. 在浮窗的“··· → 设置 → 配置联网句子服务”中填写模型和 API 密钥并开启。
   这样才会使用联网整句翻译和连贯英文解释。默认保持离线；基础离线译文质量有限。
   密钥使用此 Windows 账户加密，换电脑后需要重新填写。不要把密钥发到聊天里。
4. Word / PDF 可选中的英语文字可以划词；无障碍读取失败时会尝试临时复制并恢复剪贴板。
   可在设置中关闭此兼容方式。扫描图片型 PDF 尚不支持 OCR。
5. 在其他应用划选或双击英语文本，松开鼠标后查看结果。
   SumatraPDF 的部分模式要按阅读器提示 Ctrl+拖动来选择句子，普通拖动只会移动页面。
6. “设置 → 导入 / 管理离线词典”可导入英英和英汉词库：MDX 2.x（未加密、zlib/无压缩）或 StarDict（.ifo 与配套文件）。无需账号。
   当前不支持受保护/加密索引、旧 MDX 的 LZO 压缩或 MDD 图片音频。自备牛津等词库可由此导入；发布包没有捆绑牛津。
7. “设置 → 边缘透明度”可调 10%–50%，默认 35%；词义说明在卡片内展开。

单词：优先本地导入词库；未导入时使用简明英英 + WordNet。中文使用直接 ECDICT 英汉索引。
“中”开启后，循环点查每一层都显示当前词的中文；返回时同步恢复。
基础功能词优先显示语法意义；显式还原的词形会显示“texted → text”。
词库不是牛津、剑桥或朗文，社区释义也可能有错误或遗漏。
点词阅读：原句、英文解释、词典释义和例句里的词都可点查；蓝底高亮选中词。
释义里继续点词时复用下方词义区；左箭头或 Alt+Left 返回上一词，× 收起回到原文。
不会递归弹窗或自动追查释义中的词；仅保留最近 16 层返回记录，关闭后清空。
句子：母语译文 / 英文解释；联网模式提供整句理解，离线模式保留基础翻译和原句点词阅读。
其他母语需要导入对应离线语言包。

··· 或右键：设置、固定、生词本、输入；Ctrl+Alt+E：手动取词。
关闭卡片后程序仍在托盘运行。退出请用托盘右键菜单。
原文档若不提供可访问文本，可尝试快捷键或手动输入；图片文字暂不支持。

验证功能：双击“运行自检.cmd”，会生成自检报告.json及一张界面截图。
这些自检只使用程序自带的公开测试句子，不读取其他窗口。
如果失败，可将报告发回以定位缺失依赖。

设置中可勾选“开机自启动”，登录 Windows 后仅在托盘运行；取消勾选可关闭。
请保留 LingoLite.exe、_internal 和 models 在同一个目录，不能只复制 EXE。
UserData 在首次运行时自动生成，保存设置和生词。删除此目录会清空本机学习数据。
压缩包没有包含开发电脑上的个人设置、生词或测试记录。

卡片采用单层 26px 圆角半透明表面；系统矩形背景层已关闭。
英文句子模式：联网服务提供完整白话英文解释；离线模式仅提供原句点词阅读。

Licenses：第三方许可与相关源码。
源码与第三方对应源码另附于 LingoLite-0.3.7-Source-and-Licenses.zip，在同一发布位置提供。
使用包已移除未使用的语法分析依赖；离线句子引擎按需加载，空闲约 3 分钟后释放模型内存。
""", encoding="utf-8-sig")
    (BUNDLE / "运行自检.cmd").write_text('''@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在检查离线词典、句子模型、自启动命令与窗口，请稍候...
start "" /wait "%~dp0LingoLite.exe" --portable-check "%~dp0自检报告.json"
if errorlevel 1 (
    echo 自检未全部通过，请查看自检报告.json或UserData中的启动错误记录。
) else (
    echo 自检通过。报告已生成：自检报告.json
)
pause
'''.replace("\n", "\r\n"), encoding="utf-8")
    copy(ROOT / "LICENSE", BUNDLE / "Licenses/LingoLite-MIT.txt")
    copy(ROOT / "THIRD_PARTY_NOTICES.md", BUNDLE / "Licenses/THIRD_PARTY_NOTICES.md")
    copy(ROOT / "THIRD_PARTY_NOTICES.md", BUNDLE / "_internal/lingolite/data/licenses/THIRD_PARTY_NOTICES.md")
    for file in (ROOT / "packaging/licenses").glob("*"):
        if file.is_file():
            copy(file, BUNDLE / "Licenses" / file.name)
            copy(file, SOURCE_BUNDLE / "Licenses" / file.name)
    for file in (ROOT / "packaging/vendor-sources").glob("*.tar.xz"):
        copy(file, SOURCE_BUNDLE / "Licenses/Sources" / file.name)
    for name in ("LICENSE_PYTHON.txt", "LICENSE.txt", "LICENSE"):
        file = Path(sys.base_prefix) / name
        if file.is_file():
            copy(file, BUNDLE / "Licenses/Python" / name)
    # License files for native libraries supplied by the build interpreter.
    # Do not copy conda metadata (which can contain machine/channel information).
    native_packages = ("openssl-", "libffi-", "zlib-", "libzlib-", "bzip2-", "libexpat-", "expat-",
                       "xz-", "liblzma-", "libmpdec-", "sqlite-", "vc14_runtime-", "ucrt-", "vs2015_runtime-", "python-")
    for metadata in (Path(sys.base_prefix) / "conda-meta").glob("*.json"):
        if not metadata.name.startswith(native_packages):
            continue
        record = json.loads(metadata.read_text(encoding="utf-8"))
        cached = record.get("link", {}).get("source")
        if cached:
            licenses = Path(cached) / "info/licenses"
            for file in licenses.rglob("*"):
                if file.is_file():
                    copy(file, BUNDLE / "Licenses/native-libraries" / metadata.stem / file.relative_to(licenses))
    manifest = []
    for distribution in importlib.metadata.distributions():
        name = distribution.metadata.get("Name", "unknown")
        manifest.append({"name": name, "version": distribution.version,
                         "license": distribution.metadata.get("License-Expression") or distribution.metadata.get("License")})
        for entry in distribution.files or ():
            base = Path(entry).name.casefold()
            if not base.startswith(("license", "licence", "copying", "notice", "authors")):
                continue
            if ".." in Path(entry).parts or Path(entry).is_absolute():
                continue
            file = Path(distribution.locate_file(entry))
            if file.is_file():
                copy(file, BUNDLE / "Licenses/distributions" / name / str(entry))
    (BUNDLE / "Licenses/build-environment.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (BUNDLE / "Licenses/源码与组件说明.txt").write_text("""Qt/PySide6共享库保持独立，位于_internal/PySide6与_internal/shiboken6。
可以用接口兼容的修改版本替换这些共享库；请保留相应许可证与第三方声明。
对应版本的QtBase、QtSvg、PySide6和应用源码单独提供在同一发布位置的
LingoLite-0.3.7-Source-and-Licenses.zip。源码包与本程序包可通过同等方式获取，
正常运行只需程序包。重新分发程序时请继续提供该源码包或等效的源码获取方式。
它们的源码来自官方发布：
https://download.qt.io/official_releases/qt/6.12/6.12.0/submodules/
https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/
本应用未修改这些库。源码包中的 Source 目录提供应用源码、原始词库和构建文件。
英译中模型来源和CC BY 4.0许可见models目录；词典声明见_internal/lingolite/data/licenses。
本目录可能同时列出开发工具的许可；它不表示全部开发工具均被打包进运行时。
""", encoding="utf-8-sig")
    for directory, pattern in (("lingolite", "*.py"), ("scripts", "*.py"), ("tests", "*.py"), ("packaging", "*.py"), ("packaging", "*.spec")):
        for file in (ROOT / directory).glob(pattern):
            copy(file, SOURCE_BUNDLE / "Source" / file.relative_to(ROOT))
    for name in ("pyproject.toml", "requirements.txt", "requirements-dev.txt", "requirements-sentences.txt", "requirements-syntax.txt", "requirements-build.txt", "start_lingolite.pyw", "LICENSE", "THIRD_PARTY_NOTICES.md"):
        copy(ROOT / name, SOURCE_BUNDLE / "Source" / name)
    for name in ("wordnet.zip", "cedict.txt.gz", "simplewiktionary-20261002.jsonl.gz", "ecdict-20261112.csv.gz"):
        copy(ROOT / "data" / name, SOURCE_BUNDLE / "Source/data" / name)
    for file in (ROOT / "lingolite/data/licenses").glob("*"):
        if file.is_file():
            copy(file, SOURCE_BUNDLE / "Licenses/data" / file.name)
    copy(ROOT / "lingolite/data/import-selfcheck.mdx", SOURCE_BUNDLE / "Source/lingolite/data/import-selfcheck.mdx")
    (SOURCE_BUNDLE / "Source/README-dev.md").write_text("""# Developer sources

Normal use: download the separate portable program ZIP and run LingoLite.exe. No commands needed.

To rebuild: use Windows x64 / Python 3.13, create a venv and install requirements-build.txt.
Run scripts/build_dictionary.py to recreate the dictionaries from the included data archives.
Copy the portable program's models directory here to reuse the licensed sentence data without downloading.
Run PyInstaller using packaging/lingolite.spec. The matching unmodified Qt/PySide6 sources
are supplied in ../Licenses/Sources. Compatible modified shared libraries can replace
the corresponding libraries in the portable application's _internal directory.
For the assembly scripts, place those source archives in packaging/vendor-sources,
and the LGPL/GPL texts from ../Licenses in packaging/licenses.
""", encoding="utf-8")
    print(json.dumps({"bundle": str(BUNDLE), "files": sum(1 for p in BUNDLE.rglob("*") if p.is_file()),
                      "bytes": sum(p.stat().st_size for p in BUNDLE.rglob("*") if p.is_file())}, indent=2))


if __name__ == "__main__":
    main()

