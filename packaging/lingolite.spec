# PyInstaller one-directory bundle; Qt DLLs remain replaceable.
from pathlib import Path
import tomllib
from packaging.version import Version
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata, get_package_paths
from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

ROOT = Path(SPECPATH).resolve().parent
ASSETS = ROOT / "lingolite/assets"
release = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
windows_version = (Version(release).release + (0, 0, 0, 0))[:4]
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=windows_version, prodvers=windows_version, fileType=1),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "RibbonRead"),
            StringStruct("FileDescription", "读见 · RibbonRead"),
            StringStruct("FileVersion", release),
            StringStruct("InternalName", "LingoLite"),
            StringStruct("OriginalFilename", "LingoLite.exe"),
            StringStruct("ProductName", "读见 · RibbonRead"),
            StringStruct("ProductVersion", release),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)
datas = [(str(ROOT / "lingolite/data"), "lingolite/data"), (str(ASSETS), "lingolite/assets")]
datas += collect_data_files("ctranslate2")
datas += collect_data_files("sentencepiece")
hidden = ["ctranslate2._ext", "sentencepiece._sentencepiece"]
hidden += collect_submodules("comtypes", filter=lambda name: ".test" not in name)
binaries = collect_dynamic_libs("ctranslate2")
for package in ("spacy", "thinc", "en_core_web_sm"):
    package_data, package_binaries, package_imports = collect_all(package, exclude_datas=["**/tests/**"],
        filter_submodules=lambda name: ".tests" not in name)
    datas += package_data
    binaries += package_binaries
    hidden += package_imports
datas += copy_metadata("en-core-web-sm")
# Delvewheel's hashed CRT/OpenMP DLLs must also be visible from the bundle root;
# a dependency shared with NumPy may otherwise be deduplicated into numpy.libs.
_, sentencepiece_directory = get_package_paths("sentencepiece")
binaries += [(str(file), ".") for file in Path(sentencepiece_directory).with_name("sentencepiece.libs").glob("*.dll")]

a = Analysis(
    [str(ROOT / "packaging/windows_entry.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "tensorflow", "transformers", "jax", "jaxlib", "matplotlib", "pandas", "scipy",
              "pytest", "IPython", "notebook", "tkinter", "PyQt5", "PyQt6", "PySide2",
              "ctranslate2.converters", "ctranslate2.specs"],
    noarchive=False,
)
# Qt calls the unversioned Windows inbox ICU API. A Conda build interpreter can
# accidentally inject its incompatible, version-suffixed ICU DLL under the same
# name. It is not a dependency of this application's SQLite/ML libraries.
import pefile
filtered = []
for entry in a.binaries:
    name = Path(entry[0]).name.casefold()
    if name == "icuuc.dll":
        pe = pefile.PE(entry[1])
        exports = {item.name for item in pe.DIRECTORY_ENTRY_EXPORT.symbols}
        if b"ucnv_open" not in exports:
            continue
    if name.startswith("icudt") and name.endswith(".dll"):
        continue
    filtered.append(entry)
a.binaries = filtered
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LingoLite",
          icon=str(ASSETS / "app.ico"), version=version_info,
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False, contents_directory="_internal")
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="LingoLite")

