import http.client
import io
import json
import threading
import unittest

from PIL import Image

from yeek.engine import Cutout, NoSubject, NotDownloaded, NotEnoughMemory
from yeek.images import PhotoError
from yeek.server import MAX_UPLOAD, make_server
from yeek.worker import Worker


class FakeEngine:
    """No PyTorch, so it is safe on the test's background thread."""
    error = None
    during = None
    used = None

    def cutout(self, photo, mode):
        if self.during:
            self.during()
        if self.error:
            raise self.error
        image = photo.convert("RGBA")
        image.putpixel((0, 0), (0, 0, 0, 0))
        return Cutout(image, self.used or mode)


def picture(size=(30, 20), color="red", kind="PNG"):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, kind)
    return out.getvalue()


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.worker, self.engine = Worker(), FakeEngine()
        self.server = make_server(self.worker, self.engine, 0)
        self.port = self.server.server_address[1]
        threads = [threading.Thread(target=self.worker.run), threading.Thread(target=self.server.serve_forever)]
        for thread in threads:
            thread.start()

        def close():
            self.server.shutdown()
            self.server.server_close()
            self.worker.stop()
            for thread in threads:
                thread.join()
        self.addCleanup(close)

    def ask(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(method, path, body, {"X-Yeek": "1", **(headers or {})})
        response = connection.getresponse()
        data = response.read()
        connection.close()
        if response.getheader("Content-Type") == "application/json":
            data = json.loads(data)
        return response.status, data, response

    def add(self, **kw):
        status, photo, _ = self.ask("POST", "/api/photos", picture(**kw), {"X-File-Name": "caf%C3%A9.png"})
        self.assertEqual(status, 200)
        return photo

    def test_round_trip(self):
        photo = self.add()
        self.assertEqual((photo["name"], photo["width"], photo["height"]), ("café.png", 30, 20))
        base = f"/api/photos/{photo['id']}"
        for item in ("preview.jpg", "thumb.jpg"):
            self.assertEqual(self.ask("GET", f"{base}/{item}")[0], 200)
        self.assertEqual(self.ask("GET", f"{base}/quality.png")[0], 404)
        answer = self.ask("POST", f"{base}/cutout?mode=quality")[1]
        self.assertEqual({key: answer[key] for key in ("used", "loading", "gpu")}, {"used": "quality", "loading": 0, "gpu": 0})
        self.assertEqual(self.ask("GET", f"{base}/quality.png")[0], 200)

        status, data, response = self.ask("GET", f"{base}/save?mode=quality&background=none")
        saved = Image.open(io.BytesIO(data))
        self.assertEqual((status, saved.size, saved.mode), (200, (30, 20), "RGBA"))
        self.assertIn("caf%C3%A9-cutout.png", response.getheader("Content-Disposition"))

        data = self.ask("GET", f"{base}/save?mode=quality&background=0000ff")[1]
        self.assertEqual(Image.open(io.BytesIO(data)).getpixel((0, 0)), (0, 0, 255))

        self.assertEqual(self.ask("GET", f"{base}/save?mode=quality&background=picture")[0], 404)
        self.assertEqual(self.ask("POST", "/api/background", picture((9, 50), "lime"))[0], 200)
        data = self.ask("GET", f"{base}/save?mode=quality&background=picture")[1]
        self.assertEqual(Image.open(io.BytesIO(data)).getpixel((0, 0)), (0, 255, 0))

        self.assertEqual(self.ask("DELETE", base)[0], 200)
        self.assertEqual(self.ask("GET", f"{base}/preview.jpg")[0], 404)

    def test_reloaded_page_finds_its_photos(self):
        self.assertEqual(self.ask("GET", "/api/photos")[1], {"running": None, "photos": []})
        photo = self.add()
        answer = self.ask("POST", f"/api/photos/{photo['id']}/cutout?mode=fast")[1]
        self.assertEqual(self.ask("GET", "/api/photos")[1], {"running": None, "photos": [{**photo, "results": {"fast": answer}}]})

    def test_page_reloaded_during_a_job(self):
        key = self.add()["id"]
        runs, seen = [], []

        def during():
            runs.append(1)
            seen.append(self.ask("GET", "/api/photos")[1]["running"])
        self.engine.during = during
        url = f"/api/photos/{key}/cutout?mode=max"
        first = self.ask("POST", url)[1]
        self.assertEqual(seen, [{"id": key, "mode": "max"}])
        self.assertEqual(self.ask("POST", url)[1], first)
        self.assertEqual(len(runs), 1, "the same cut-out was made twice")

    def test_a_result_that_fell_back_to_fast_can_be_made_again(self):
        url = f"/api/photos/{self.add()['id']}/cutout?mode=quality"
        self.engine.used = "fast"
        self.assertEqual(self.ask("POST", url)[1]["used"], "fast")
        self.engine.used = None
        self.assertEqual(self.ask("POST", url)[1]["used"], "quality")

    def test_progress_can_be_read_while_a_photo_runs(self):
        key = self.add()["id"]
        seen = []

        def during():
            for step in (("loading", None), ("cutting", 0.5)):
                self.engine.report(*step)
                seen.append(self.ask("GET", "/api/progress")[1])
        self.engine.during = during
        self.ask("POST", f"/api/photos/{key}/cutout?mode=fast")
        self.assertEqual(seen, [{"id": key, "mode": "fast", "stage": "loading", "value": None},
                                {"id": key, "mode": "fast", "stage": "cutting", "value": 0.5}])
        self.assertEqual(self.ask("GET", "/api/progress")[1], {})
        self.engine.during, self.engine.error = None, NoSubject("none")
        self.assertEqual(self.ask("POST", f"/api/photos/{key}/cutout?mode=quality")[0], 422)
        self.assertEqual(self.ask("GET", "/api/progress")[1], {})

    def test_photos_open_and_save_while_another_runs(self):
        first = self.add()["id"]
        self.ask("POST", f"/api/photos/{first}/cutout?mode=fast")
        done = []

        def during():
            self.add()
            done.append(self.ask("GET", f"/api/photos/{first}/save?mode=fast&background=ffffff")[0])
        self.engine.during = during
        self.ask("POST", f"/api/photos/{first}/cutout?mode=quality")
        self.assertEqual(done, [200])

    def test_live_usage(self):
        status, answer, _ = self.ask("GET", "/api/usage")
        self.assertEqual((status, set(answer)), (200, {"cpu", "ram", "gpu"}))

    def test_extremely_long_picture(self):
        photo = self.add(size=(70000, 100))
        self.assertEqual((photo["width"], photo["height"]), (70000, 100))

    def test_messages_reach_the_page(self):
        status, answer, _ = self.ask("POST", "/api/photos", b"junk", {"X-File-Name": "notes.txt"})
        self.assertEqual(status, 422)
        self.assertIn("notes.txt", answer["error"])
        url = f"/api/photos/{self.add()['id']}/cutout?mode=max"
        for error, status, code in ((NoSubject("none"), 422, "no-subject"), (NotEnoughMemory("ram"), 503, "memory"),
                                    (NotDownloaded("get it"), 503, "missing"), (PhotoError("too big now"), 503, "memory")):
            self.engine.error = error
            got, answer, _ = self.ask("POST", url)
            self.assertEqual((got, answer["code"], answer["error"]), (status, code, str(error)))

    def test_a_crash_in_one_job_does_not_stop_the_next(self):
        url = f"/api/photos/{self.add()['id']}/cutout?mode=fast"
        self.engine.error = RuntimeError("boom (expected in this test)")
        self.assertEqual(self.ask("POST", url)[0], 500)
        self.engine.error = None
        self.assertEqual(self.ask("POST", url)[0], 200)

    def test_other_websites_are_refused(self):
        self.assertEqual(self.ask("GET", "/", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.ask("POST", "/api/photos", picture(), {"X-Yeek": "0"})[0], 403)

    def test_bad_requests(self):
        key = self.add()["id"]
        for method, path, status in (
                ("GET", "/../app.py", 404), ("GET", "/%2e%2e/app.py", 404), ("GET", "/api/photos/zz", 404),
                ("POST", f"/api/photos/{key}/cutout?mode=best", 400), ("POST", f"/api/photos/{key}/cutout", 400),
                ("GET", f"/api/photos/{key}/save?mode=fast&background=red", 400),
                ("POST", "/api/photos/0123456789abcdef/cutout?mode=fast", 404)):
            self.assertEqual(self.ask(method, path)[0], status, path)
        self.assertEqual(self.ask("POST", "/api/photos", b"x", {"Content-Length": str(MAX_UPLOAD + 1)})[0], 413)

    def test_page_is_served(self):
        for path in ("/", "/app.css", "/app.js", "/settings.js", "/InterVariable.woff2"):
            self.assertEqual(self.ask("GET", path)[0], 200)


if __name__ == "__main__":
    unittest.main()
