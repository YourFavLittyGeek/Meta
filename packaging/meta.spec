# PyInstaller: DALIL with Python and every library inside, so nothing else has to be installed.
import sys
from importlib.metadata import version
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

from meta_engine.web.licences import python_text

licences = Path(SPECPATH).parent / "build" / "licences-python.txt"
licences.write_text(python_text(), "utf-8")

a = Analysis(
    ["launch.py"],
    pathex=[".."],
    datas=[("../meta_engine/web/static", "meta_engine/web/static"), ("../meta_engine/core/frameworks.json", "meta_engine/core"), ("../meta_engine/ai/*.json", "meta_engine/ai"), ("../meta_engine/ai/prompts", "meta_engine/ai/prompts"), (str(licences), "meta_engine/web"), *copy_metadata("meta-engine"), *collect_data_files("rapidocr")],
    hiddenimports=[*collect_submodules("uvicorn"), *collect_submodules("rapidfuzz"), *collect_submodules("rapidocr"), "google.genai", *(["Vision", "objc"] if sys.platform == "darwin" else [])],
    excludes=["streamlit", "pyarrow", "matplotlib", "scipy", "tkinter", "pytest", "docling", "IPython", "altair"],
)
exe = EXE(
    PYZ(a.pure), a.scripts, exclude_binaries=True, name="DALIL", console=False, icon="../build/icon.png",
)
files = COLLECT(exe, a.binaries, a.datas, name="DALIL")
if sys.platform == "darwin":
    app = BUNDLE(
        files, name="DALIL.app", icon="../build/icon.png", bundle_identifier="io.github.yourfavlittygeek.meta", version=version("meta-engine"),
        info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "12.0", "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}},
    )
