"""The desktop app: META in its own window, with its data in the user's app folder."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

TITLE = "META"
PORT = 8600  # kept the same between launches, because the window's saved choices belong to the address


def data_folder() -> Path:
    if override := os.environ.get("META_DATA_DIR"):
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "META"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "META"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "META"


def _show_running_window() -> bool:
    """Windows starts a second copy when the icon is clicked again. Bring the first one forward instead."""
    if sys.platform != "win32":
        return False
    import ctypes

    user32 = ctypes.windll.user32
    ctypes.WinDLL("kernel32", use_last_error=True).CreateMutexW(None, False, "Local\\META-desktop")  # Windows frees it when META closes
    if ctypes.get_last_error() != 183:  # already exists
        return False
    if window := user32.FindWindowW(None, TITLE):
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
    raise RuntimeError("META could not open a local address.")


def _check(window, result: list[str]) -> None:
    """For the build: prove that the packed app opens, draws its page, and closes."""
    for _ in range(60):
        time.sleep(1)
        try:
            text = window.evaluate_js("document.querySelector('h1')?.innerText ?? ''")
        except Exception as exc:  # the page may still be loading
            text = f"({exc})"
        if text and not text.startswith("("):
            result.append(text)
            break
    window.destroy()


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

    from meta_engine.web import local_ai
    from meta_engine.web.server import create_app

    sock = _socket()
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(create_app(folder / "meta_engine.db"), log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    local_ai.start_if_chosen()
    shown: list[str] = []
    try:
        import webview

        webview.settings["ALLOW_DOWNLOADS"] = True
        window = webview.create_window(TITLE, url, width=1360, height=880, min_size=(420, 560), background_color="#000000", text_select=True)
        webview.start(_check if check else None, (window, shown) if check else None, private_mode=False, storage_path=str(folder / "window"))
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
    if check:
        Path(os.environ.get("META_CHECK_FILE", "check.txt")).write_text(shown[0] if shown else "NOTHING SHOWN", "utf-8")
        return 0 if shown else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
