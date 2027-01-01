"""The local web server. Its threads only pass data along; the worker does the real work."""
import json
import re
import secrets
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .monitor import Monitor

STATIC = Path(__file__).resolve().parent / "static"
PAGES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/settings.js": ("settings.js", "text/javascript; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/InterVariable.woff2": ("InterVariable.woff2", "font/woff2"),
}
MAX_UPLOAD = 200 * 2**20
PHOTO = re.compile(r"^/api/photos/([0-9a-f]{16})(?:/([a-z]+(?:\.[a-z]+)?))?$")


class Problem(Exception):
    """An error with a message for the user."""

    def __init__(self, status: int, message: str, code: str = ""):
        super().__init__(message)
        self.status, self.message, self.code = status, message, code


class Photo:
    def __init__(self, name, data, size, preview, thumb):
        self.name, self.data, self.size = name, data, size
        self.preview, self.thumb = preview, thumb
        self.cutouts = {}  # mode -> PNG bytes
        self.answers = {}  # mode -> what the page was told about it


class Library:
    """Photos and results, in memory only. cutout runs on the main thread, the rest on any."""

    def __init__(self, engine):
        from . import images
        self.images = images
        self.engine = engine
        self.photos: dict[str, Photo] = {}
        self.background = None  # (picture, JPEG bytes)
        self.progress = {}  # the running cut-out; replaced whole, so any thread may read it

    def add(self, data: bytes, name: str) -> dict:
        try:
            picture = self.images.open_photo(data, name)
        except self.images.PhotoError as error:
            raise Problem(422, str(error)) from None
        key = secrets.token_hex(8)
        self.photos[key] = Photo(name, data, picture.size, self.images.to_jpeg(picture, 4096),
                                 self.images.to_jpeg(picture, 200))
        return {"id": key, "name": name, "width": picture.width, "height": picture.height}

    def cutout(self, key: str, mode: str) -> dict:
        from .engine import NoSubject, NotDownloaded, NotEnoughMemory
        photo = self.find(key)
        # A page reloaded during a job asks for it again. A weaker result (used Fast) is remade.
        done = photo.answers.get(mode)
        if done and done["used"] == mode:
            return done
        start = time.perf_counter()

        def report(stage, value=None):
            self.progress = {"id": key, "mode": mode, "stage": stage, "value": value}
        report("cutting", 0)
        self.engine.report = report
        try:
            result = self.engine.cutout(self.images.open_photo(photo.data, photo.name), mode)
            report("cutting", 0.96)
            png = self.images.to_png(result.image)
        except NoSubject as error:
            raise Problem(422, str(error), "no-subject") from None
        except NotEnoughMemory as error:
            raise Problem(503, str(error), "memory") from None
        except self.images.PhotoError as error:  # it opened before, so now memory is short
            raise Problem(503, str(error), "memory") from None
        except NotDownloaded as error:
            raise Problem(503, str(error), "missing") from None
        finally:
            self.progress = {}
        seconds = time.perf_counter() - start
        photo.cutouts[mode] = png
        photo.answers[mode] = {"mode": mode, "used": result.used, "note": result.note, "seconds": round(seconds, 1),
                               "loading": round(result.loading, 1), "gpu": round(result.gpu_gb, 1)}
        return photo.answers[mode]

    def list(self) -> dict:
        """What is open, so a reloaded page can carry on."""
        progress = self.progress
        running = {"id": progress["id"], "mode": progress["mode"]} if progress else None
        return {"running": running, "photos": [
            {"id": key, "name": photo.name, "width": photo.size[0], "height": photo.size[1],
             "results": dict(photo.answers)}
            for key, photo in tuple(self.photos.items())]}

    def set_background(self, data: bytes, name: str) -> dict:
        try:
            picture = self.images.open_photo(data, name)
        except self.images.PhotoError as error:
            raise Problem(422, str(error)) from None
        self.background = (picture, self.images.to_jpeg(picture, 2560))
        return {"name": name}

    def save(self, key: str, mode: str, background: str) -> bytes:
        import io
        from PIL import Image
        png = self.png(key, mode)
        if background == "none":
            return png
        cutout = Image.open(io.BytesIO(png))
        if background == "picture":
            if not self.background:
                raise Problem(404, "Choose a background picture first.")
            return self.images.to_png(self.images.add_background(cutout, picture=self.background[0]))
        return self.images.to_png(self.images.add_background(cutout, color=background))

    def find(self, key: str) -> Photo:
        photo = self.photos.get(key)
        if photo is None:
            raise Problem(404, "That photo is no longer open. Add it again.")
        return photo

    def png(self, key: str, mode: str) -> bytes:
        png = self.find(key).cutouts.get(mode)
        if png is None:
            raise Problem(404, "That cut-out isn't ready.")
        return png


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def do_GET(self):
        self._answer(self._get)

    def do_POST(self):
        self._answer(self._post)

    def do_DELETE(self):
        self._answer(self._delete)

    # Routes

    def _get(self, path, query):
        library = self.server.library
        if path in PAGES:
            name, kind = PAGES[path]
            return self._send(200, (STATIC / name).read_bytes(), kind)
        if path == "/api/hello":
            return self._json({"app": "yeek.bg"})
        if path == "/api/photos":
            return self._json(library.list())
        if path == "/api/progress":
            return self._json(library.progress)
        if path == "/api/usage":
            return self._json(self.server.monitor.read())
        if path == "/api/background.jpg":
            if not library.background:
                raise Problem(404, "No background picture.")
            return self._send(200, library.background[1], "image/jpeg")
        if match := PHOTO.match(path):
            key, item = match.groups()
            photo = library.find(key)
            if item == "preview.jpg":
                return self._send(200, photo.preview, "image/jpeg")
            if item == "thumb.jpg":
                return self._send(200, photo.thumb, "image/jpeg")
            if item == "save":
                mode, background = self._mode(query), query.get("background", ["none"])[0]
                if not re.fullmatch(r"none|picture|[0-9a-fA-F]{6}", background):
                    raise Problem(400, "Unknown background.")
                data = library.save(key, mode, background)
                name = f"{Path(photo.name).stem or 'photo'}-cutout.png"
                return self._send(200, data, "image/png", {
                    "Content-Disposition": f"attachment; filename=\"cutout.png\"; filename*=UTF-8''{quote(name, safe='')}"})
            if item and item.removesuffix(".png") in self.server.modes and item.endswith(".png"):
                return self._send(200, library.png(key, item.removesuffix(".png")), "image/png")
        raise Problem(404, "Not found.")

    def _post(self, path, query):
        library, worker = self.server.library, self.server.worker
        if path in ("/api/photos", "/api/background"):
            name = Path(unquote(self.headers.get("X-File-Name", "")).replace("\\", "/")).name or "photo"
            action = library.add if path == "/api/photos" else library.set_background
            data = self._body()
            # Not through the worker, so new photos open while a cut-out is running.
            with self.server.opening:  # one at a time, which keeps memory use down
                answer = action(data, name)
            return self._json(answer)
        match = PHOTO.match(path)
        if match and match.group(2) == "cutout":
            return self._json(worker.call(library.cutout, match.group(1), self._mode(query)))
        raise Problem(404, "Not found.")

    def _delete(self, path, query):
        match = PHOTO.match(path)
        if not match or match.group(2):
            raise Problem(404, "Not found.")
        self.server.library.photos.pop(match.group(1), None)
        self._json({})

    # Helpers

    def _mode(self, query) -> str:
        mode = query.get("mode", [""])[0]
        if mode not in self.server.modes:
            raise Problem(400, "Unknown mode.")
        return mode

    def _body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise Problem(411, "The upload has no size.") from None
        if not 0 <= length <= MAX_UPLOAD:
            raise Problem(413, f"That file is too large. The limit is {MAX_UPLOAD // 2**20} MB.")
        data = self.rfile.read(length)
        self.body_read = True
        if len(data) != length:
            raise Problem(400, "The upload was cut off. Try again.")
        return data

    def _answer(self, route):
        self.body_read = self.headers.get("Content-Length", "0") == "0" and "Transfer-Encoding" not in self.headers
        try:
            # Only this PC's own page may talk to the server. This stops other websites
            # open in the same browser from reaching it.
            port = self.server.server_address[1]
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                raise Problem(403, "Not allowed.")
            if self.command != "GET" and self.headers.get("X-Yeek") != "1":
                raise Problem(403, "Not allowed.")
            url = urlsplit(self.path)
            route(url.path, parse_qs(url.query))
        except Problem as problem:
            self._json({"error": problem.message, "code": problem.code}, problem.status)
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self._json({"error": "Something went wrong. The black Yeek.bg window has the details."}, 500)

    def _json(self, value, status=200):
        self._send(status, json.dumps(value).encode(), "application/json")

    def _send(self, status, data, kind, headers=None):
        try:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            if not self.body_read:  # unread upload data would be mistaken for the next request
                self.close_connection = True
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
        except (ConnectionError, TimeoutError):
            self.close_connection = True  # the page was closed or reloaded

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows, True would let two copies share a port

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def make_server(worker, engine, port: int, modes=("fast", "quality", "max", "hair")) -> Server:
    server = Server(("127.0.0.1", port), Handler)
    server.worker, server.library, server.modes = worker, Library(engine), modes
    server.opening = threading.Lock()
    server.monitor = Monitor(getattr(engine, "gpu_address", None))
    return server
