"""Take the README screenshots with a headless browser (Edge or Chrome).

    uv run python docs/img/capture.py http://localhost:8501 [names...]

The app must be running with the sample data already applied ("welcome" needs an
empty company instead; name the shots to take only some). It only reads pages:
nothing is clicked or changed.

Streamlit draws the page after it loads, over a websocket, so the browser is driven
through its debugging protocol: open the page, wait for real, then take the picture.
Only the standard library is used to talk to it, plus Pillow (already installed with
Streamlit) to trim the empty space.
"""

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

HERE = Path(__file__).resolve().parent
WIDTH = 1440
PORT = 9333
WAIT_SECONDS = 12
ATTEMPTS = 3
MIN_HEIGHT = 500
SIDEBAR = 310
CONTENT = 245
"""Anything darker than this counts as content; the white background doesn't."""
BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
)
# name: (page, language, height of the window)
SHOTS = {
    # Only with an empty company: otherwise the first screen jumps to the numbers.
    "welcome": ("", "es", 1000),
    "welcome-en": ("", "en", 1000),
    # Right after loading the sample, before answering anything.
    "review": ("review", "es", 1700),
    "numbers": ("numbers", "es", 3200),
    "owner": ("owner", "es", 1700),
    "numbers-en": ("numbers", "en", 3200),
    "advisor": ("advisor", "es", 1400),
    "audit": ("audit", "es", 1000),
    "tables": ("tables", "es", 1800),
    "data": ("data", "es", 1100),
    # Needs two or more companies.
    "clients": ("clients", "es", 1500),
}


def _browser() -> str:
    for candidate in BROWSERS:
        found = shutil.which(candidate) or (candidate if os.path.exists(candidate) else None)
        if found:
            return found
    sys.exit("No Edge or Chrome found.")


class _Socket:
    """The smallest websocket client the debugging protocol needs (text frames only)."""

    def __init__(self, url: str) -> None:
        parts = urlsplit(url)
        self._sock = socket.create_connection((parts.hostname, parts.port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET {parts.path} HTTP/1.1\r\nHost: {parts.netloc}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(request.encode())
        response = b""
        while b"\r\n\r\n" not in response:
            response += self._sock.recv(1)
        self._id = 0

    def _read(self, size: int) -> bytes:
        data = b""
        while len(data) < size:
            chunk = self._sock.recv(size - len(data))
            if not chunk:
                raise ConnectionError("the browser closed the connection")
            data += chunk
        return data

    def _frame(self) -> str:
        message = b""
        while True:
            first, second = self._read(2)
            size = second & 0x7F
            if size == 126:
                size = struct.unpack(">H", self._read(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._read(8))[0]
            message += self._read(size)
            if first & 0x80:
                return message.decode()

    def call(self, method: str, **params: object) -> dict[str, object]:
        """Send a command and wait for its answer."""
        self._id += 1
        payload = json.dumps({"id": self._id, "method": method, "params": params}).encode()
        mask = os.urandom(4)
        header = bytes([0x81])
        if len(payload) < 126:
            header += bytes([0x80 | len(payload)])
        else:
            header += bytes([0x80 | 126]) + struct.pack(">H", len(payload))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(header + mask + masked)
        while True:
            answer = json.loads(self._frame())
            if answer.get("id") == self._id:
                result = answer.get("result", {})
                return result if isinstance(result, dict) else {}


def _trim(path: Path) -> None:
    """Without the empty space under the last element. The sidebar is grey all the way
    down, so only the main part is measured."""
    with Image.open(path) as image:
        main = image.convert("L").crop((SIDEBAR, 0, image.width, image.height))
        # Pure black is the browser past the end of the page, not content.
        box = main.point(lambda v: 255 if 0 < v < CONTENT else 0).getbbox()
        # Nothing drawn yet: too short to count, so it is taken again.
        bottom = min(image.height, box[3] + 40) if box else 1
        image.crop((0, 0, image.width, bottom)).save(path, optimize=True)


def _shoot(page: _Socket, url: str, height: int, path: Path) -> None:
    page.call(
        "Emulation.setDeviceMetricsOverride",
        width=WIDTH,
        height=height,
        deviceScaleFactor=1,
        mobile=False,
    )
    page.call("Page.navigate", url=url)
    time.sleep(WAIT_SECONDS)
    shot = page.call("Page.captureScreenshot", format="png")
    path.write_bytes(base64.b64decode(str(shot["data"])))
    _trim(path)


def main() -> None:
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8501"
    only = set(sys.argv[2:])
    with tempfile.TemporaryDirectory() as profile:
        command = [
            _browser(),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--hide-scrollbars",
            f"--user-data-dir={profile}",
            f"--remote-debugging-port={PORT}",
            "about:blank",
        ]
        # A fixed command with our own arguments.
        browser = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
        try:
            time.sleep(3)
            # Only this computer's debugging port.
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list") as answer:  # noqa: S310
                target = next(t for t in json.load(answer) if t["type"] == "page")
            page = _Socket(target["webSocketDebuggerUrl"])
            for name, (path_part, lang, height) in SHOTS.items():
                if only and name not in only:
                    continue
                path = HERE / f"{name}.png"
                # A first visit can catch the page half drawn: then it tries again.
                for _ in range(ATTEMPTS):
                    _shoot(page, f"{base}/{path_part}?lang={lang}", height, path)
                    with Image.open(path) as image:
                        size = image.size
                    if size[1] >= MIN_HEIGHT:
                        break
                print(f"{path.name}: {size}")
        finally:
            browser.terminate()
            browser.wait(timeout=30)


if __name__ == "__main__":
    main()
