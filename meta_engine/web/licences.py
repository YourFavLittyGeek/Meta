"""The licences of everything DALIL is built with. They are free, and ask that their texts come with the app.

The web parts are written into static/licences-web.txt by the frontend build. The Python parts are read from
the installed packages, and written into a file when the desktop app is built, because the packages are not there later.
"""

from __future__ import annotations

import re
import sys
import sysconfig
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).parent
_LICENCE_FILE = re.compile(r"(licen[cs]e|copying|notice)", re.IGNORECASE)
_LINE = "=" * 78


def _entry(name: str, licence: str, texts: list[str]) -> str:
    return f"{_LINE}\n{name}\nLicence: {licence}\n{_LINE}\n\n" + ("\n\n".join(texts) or "The package comes without a separate licence text.") + "\n"


def _python() -> str:
    folders = [Path(sysconfig.get_paths()["stdlib"]), Path(sys.base_prefix)]
    found = next((f / "LICENSE.txt" for f in folders if (f / "LICENSE.txt").is_file()), None)
    text = found.read_text("utf-8", errors="replace") if found else "The full text is at https://docs.python.org/3/license.html"
    return _entry(f"Python {sys.version.split()[0]}", "Python Software Foundation License", [text])


def python_text() -> str:
    parts = {}
    for package in metadata.distributions():
        about = package.metadata
        name = about["Name"]
        if not name or name.lower() == "meta-engine":
            continue
        kinds = [c.split("::")[-1].strip() for c in about.get_all("Classifier") or [] if c.startswith("License ::")]
        licence = about.get("License-Expression") or ", ".join(kinds) or (about.get("License") or "see below").strip().splitlines()[0]
        texts = []
        for file in package.files or []:
            path = Path(str(package.locate_file(file)))
            if _LICENCE_FILE.search(file.name) and file.suffix.lower() not in (".py", ".pyc", ".pyi") and path.is_file():
                texts.append(path.read_text("utf-8", errors="replace").strip())
        parts[name.lower()] = _entry(f"{name} {package.version}", licence, list(dict.fromkeys(texts)))
    places = [HERE.parents[1] / "LICENSE", *HERE.parents[1].glob("meta_engine-*.dist-info/licenses/LICENSE")]  # from source, or installed
    dalil = [_entry("DALIL", "All rights reserved", [p.read_text("utf-8").strip()]) for p in places if p.is_file()][:1]
    return "\n".join([*dalil, _python(), *(parts[k] for k in sorted(parts))])


def full_text() -> str:
    packed = HERE / "licences-python.txt"
    web = HERE / "static" / "licences-web.txt"
    return "\n".join([
        "DALIL is built with these free, open-source tools. Thank you to the people who make them.\n",
        web.read_text("utf-8") if web.is_file() else "",
        packed.read_text("utf-8") if packed.is_file() else python_text(),
    ])
