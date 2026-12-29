"""The desktop app: Murph in its own window, with its data in the user's app folder."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

TITLE = "Murph"
OLD = ("META", "DALIL")  # the name until version 1.1, and until 1.14
PORT = 8600  # kept the same between launches, because the window's saved choices belong to the address


def data_folder() -> Path:
    if override := os.environ.get("META_DATA_DIR"):
        return Path(override)
    if sys.platform == "darwin":
        place = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        place = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        place = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    # Projects made under the old name stay where they are, so an update never loses them
    for name in OLD:
        if (place / name / "meta_engine.db").is_file():
            return place / name
    return place / TITLE


def _show_running_window() -> bool:
    """Windows starts a second copy when the icon is clicked again. Bring the first one forward instead."""
    if sys.platform != "win32":
        return False
    import ctypes

    user32 = ctypes.windll.user32
    ctypes.WinDLL("kernel32", use_last_error=True).CreateMutexW(None, False, "Local\\META-desktop")  # Windows frees it when Murph closes
    if ctypes.get_last_error() != 183:  # already exists
        return False
    if window := next((w for t in (TITLE, *reversed(OLD)) if (w := user32.FindWindowW(None, t))), None):
        user32.ShowWindow(window, 9)
        user32.SetForegroundWindow(window)
    return True


def _socket():
    import socket

    for port in (PORT, 0):
        s = socket.socket()
        if sys.platform != "win32":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return s
        except OSError:
            s.close()
    raise RuntimeError("Murph could not open a local address.")


def _fit(screens) -> tuple[int, int]:
    """Room for the PDF beside the values, but never larger than a small laptop's screen."""
    if not screens:
        return 1360, 880
    return max(420, min(1360, int(screens[0].width) - 40)), max(560, min(880, int(screens[0].height) - 110))


def _watch(app, seen: threading.Event, broken: threading.Event):
    """For the build check: notices when the page's own code runs, since that is what asks for the projects, and any error."""

    async def watched(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/api/projects":
            seen.set()

        async def answer(event):
            if event["type"] == "http.response.start" and event["status"] >= 500:
                broken.set()
            await send(event)

        await app(scope, receive, answer)

    return watched


def _check(window, seen: threading.Event) -> None:
    seen.wait(60)
    time.sleep(12)  # long enough for the build to take a picture
    window.destroy()


def _reads_scans(folder: Path) -> bool:
    """For the build check: the packed app can read a picture, and the table reader is there too."""
    from PIL import Image, ImageDraw, ImageFont

    from meta_engine.pipeline.ocr import _apple, read_scans, saved_pages
    from meta_engine.pipeline.tables import tables_by_page

    page = Image.new("RGB", (1240, 1754), "white")
    ImageDraw.Draw(page).text((120, 200), "Live birth 27 of 128 women", fill="black", font=ImageFont.load_default(48))
    scan = folder / "check.pdf"
    page.save(scan, resolution=150)
    read_scans(scan, [1])
    tables_by_page(scan, [1])
    if sys.platform == "darwin" and "27 of 128" not in " ".join(line[4] for line in _apple(page)):
        return False  # reading would still work, but slowly
    return "27 of 128" in saved_pages(scan).get(1, "")


def main() -> int:
    check = "--check" in sys.argv
    folder = data_folder()
    folder.mkdir(parents=True, exist_ok=True)
    os.chdir(folder)  # settings, the local AI and the database are all found from here
    if sys.stdout is None or sys.stderr is None:  # a windowed app has no console, and the server writes to one
        log = open(folder / "meta.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    if not check and _show_running_window():
        return 0

    import uvicorn

    from meta_engine.core import network
    from meta_engine.web import local_ai
    from meta_engine.web.server import create_app

    seen, broken = threading.Event(), threading.Event()
    app = create_app(folder / "meta_engine.db")
    sock = _socket()
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(_watch(app, seen, broken) if check else app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    network.prepare()
    local_ai.start_if_chosen()
    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        width, height = _fit(webview.screens)
        window = webview.create_window(TITLE, url, width=width, height=height, min_size=(420, 560), background_color="#000000", text_select=True)
        window.events.closing += local_ai.stop_program  # quitting from the Mac menu ends the process without coming back here
        webview.start(_check if check else None, (window, seen) if check else None, private_mode=False, storage_path=str(folder / "window"))
    except Exception as exc:  # no usable web view: the app still works in the browser
        print(f"The window could not open: {exc}")
        if check:
            raise
        import webbrowser

        webbrowser.open(url)
        thread.join()
    finally:
        server.should_exit = True
        thread.join(5)
        local_ai.stop_program()
    if check and not seen.is_set():
        print("The window opened, but the page did not start.")
        return 1
    if broken.is_set():
        print("The window opened, but a request failed.")
        return 1
    if check and not _reads_scans(folder):
        print("The window opened, but a scanned page could not be read.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
