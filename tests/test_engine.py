import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import torch
from PIL import Image, ImageDraw

import get_models
from yeek import engine
from yeek.engine import Engine, NoSubject, NotDownloaded, NotEnoughMemory


def mask(size, box):
    image = Image.new("L", size, 0)
    if box:
        ImageDraw.Draw(image).rectangle(box, fill=255)
    return image


class FakeModel(unittest.TestCase):
    """Decisions around the model, with the model itself replaced."""

    def setUp(self):
        self.engine = Engine()
        self.engine.device = "cpu"
        self.engine.prepare = mock.Mock()
        self.photo = Image.new("RGB", (400, 400), "red")
        patch = mock.patch.object(engine, "free_ram_gb", return_value=8.0)
        self.free = patch.start()
        self.addCleanup(patch.stop)

    def answers(self, *results):
        self.engine._mask = mock.Mock(side_effect=results)

    def test_zoom_pass_is_used_when_it_agrees(self):
        closer = lambda photo, size: mask(photo.size, (24, 24, photo.width - 25, photo.height - 25))
        self.engine._mask = mock.Mock(side_effect=[mask((400, 400), (100, 100, 199, 199)), None])
        first = self.engine._mask
        self.engine._mask = mock.Mock(side_effect=lambda p, s: closer(p, s) if p.width < 400 else first(p, s))
        out = self.engine.cutout(self.photo, "quality")
        self.assertEqual(self.engine._mask.call_count, 2)
        self.assertEqual(out.image.size, (400, 400))
        self.assertEqual(out.image.getpixel((150, 150))[3], 255)
        self.assertEqual(out.image.getpixel((300, 300))[3], 0)
        self.assertEqual(out.image.getpixel((100, 100))[3], 0)  # only the closer look leaves this corner out

    def test_zoom_pass_is_ignored_when_it_disagrees(self):
        whole = mask((400, 400), (100, 100, 199, 199))
        self.engine._mask = mock.Mock(side_effect=lambda p, s: whole if p.width == 400 else mask(p.size, (0, 0, 9, 9)))
        out = self.engine.cutout(self.photo, "quality")
        self.assertEqual(out.image.getpixel((150, 150))[3], 255)

    def test_no_second_look_when_the_subject_fills_the_photo(self):
        self.answers(mask((400, 400), (10, 10, 389, 389)))  # one answer only: asking twice would fail
        self.engine.cutout(self.photo, "fast")

    def test_loading_time_starts_again_for_each_photo(self):
        self.engine._loading = 99  # left over from the photo before
        self.answers(mask((400, 400), (10, 10, 389, 389)))
        self.assertEqual(self.engine.cutout(self.photo, "fast").loading, 0)

    def test_no_subject(self):
        self.answers(mask((400, 400), None))
        with self.assertRaises(NoSubject):
            self.engine.cutout(self.photo, "quality")

    def test_out_of_memory_retries_then_uses_fast_and_says_so(self):
        full = mask((400, 400), (0, 0, 399, 399))
        self.answers(torch.OutOfMemoryError(), full)
        out = self.engine.cutout(self.photo, "quality")
        self.assertEqual((out.used, out.note), ("quality", ""))
        self.answers(torch.OutOfMemoryError(), torch.OutOfMemoryError(), full)
        out = self.engine.cutout(self.photo, "quality")
        self.assertEqual(out.used, "fast")
        self.assertIn("Fast", out.note)
        self.answers(*[torch.OutOfMemoryError()] * 3)
        with self.assertRaises(NotEnoughMemory):
            self.engine.cutout(self.photo, "quality")

    def test_running_out_of_normal_memory_counts_too(self):
        full = mask((400, 400), (0, 0, 399, 399))
        self.answers(RuntimeError("DefaultCPUAllocator: not enough memory"), MemoryError(), full)
        self.assertEqual(self.engine.cutout(self.photo, "quality").used, "fast")
        self.answers(RuntimeError("something else"))
        with self.assertRaisesRegex(RuntimeError, "something else"):
            self.engine.cutout(self.photo, "quality")

    def test_out_of_memory_is_reported_even_when_fast_is_missing(self):
        self.engine.prepare.side_effect = lambda mode: self.missing() if mode == "fast" else None
        self.answers(torch.OutOfMemoryError(), torch.OutOfMemoryError())
        with self.assertRaises(NotEnoughMemory):
            self.engine.cutout(self.photo, "quality")

    def missing(self):
        raise NotDownloaded("Fast")

    def test_big_modes_need_ram_to_match_the_pc(self):
        self.assertEqual(self.engine._needed_ram_gb("max"), engine.CPU_RAM_GB)
        self.assertEqual(self.engine._needed_ram_gb("quality"), 0)
        self.engine.device = "cuda"
        for gpu, need in ((4, 5.0), (12, 1.0)):
            with mock.patch.object(torch.cuda, "get_device_properties", return_value=mock.Mock(total_memory=gpu * 2**30)):
                self.assertEqual(self.engine._needed_ram_gb("max"), need)

    def test_a_gpu_too_old_for_pytorch_is_not_used(self):
        with mock.patch.object(torch.cuda, "is_available", return_value=True):
            for error, device in ((RuntimeError("no kernel image is available"), "cpu"), (torch.OutOfMemoryError(), "cuda")):
                with mock.patch.object(torch, "ones", side_effect=error):
                    self.assertEqual(Engine().device, device)

    def test_big_modes_refuse_when_ram_is_low(self):
        self.free.return_value = 2.0
        for mode in ("max", "hair"):
            with self.assertRaisesRegex(NotEnoughMemory, "Quality"):
                self.engine.cutout(self.photo, mode)
        self.engine.prepare.assert_not_called()


class Downloads(unittest.TestCase):
    def test_missing_model_says_how_to_get_it(self):
        with tempfile.TemporaryDirectory() as empty, mock.patch.object(engine, "ROOT", Path(empty)):
            with self.assertRaisesRegex(NotDownloaded, "Hair & fur.*Setup.bat"):
                Engine().prepare("hair")

    def test_a_damaged_model_is_not_used(self):
        test = Engine()
        test.blocked = ["BiRefNet"]
        with self.assertRaisesRegex(NotDownloaded, "damaged.*type Y"):
            test.prepare("quality")

    def test_loading_time_is_measured(self):
        from transformers import AutoModelForImageSegmentation as Loader
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(engine, "ROOT", Path(folder)), \
                mock.patch.object(Loader, "from_pretrained", side_effect=lambda *a, **k: time.sleep(.05) or mock.MagicMock()), \
                mock.patch.object(Engine, "_add_marks"):
            weights = Path(folder, "models", "BiRefNet", "model.safetensors")
            weights.parent.mkdir(parents=True)
            weights.touch()
            test = Engine()
            test.prepare("quality")
            self.assertGreaterEqual(test._loading, .04)

    def test_setup_notices_a_damaged_file(self):
        with tempfile.TemporaryDirectory() as folder:
            good = {"a.py": hashlib.sha256(b"good").hexdigest()}
            self.assertFalse(get_models.ready(Path(folder), good))
            Path(folder, "a.py").write_bytes(b"bad")
            self.assertFalse(get_models.ready(Path(folder), good))
            Path(folder, "a.py").write_bytes(b"good")
            self.assertTrue(get_models.ready(Path(folder), good))

    def test_setup_downloads_every_model_the_app_uses(self):
        self.assertEqual({mode.model for mode in engine.MODES.values()}, set(get_models.MODELS))


if __name__ == "__main__":
    unittest.main()
