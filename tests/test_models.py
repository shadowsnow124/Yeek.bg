"""Runs the real models on the drawn sample, whose right answer is known. Takes about a minute."""
import sys
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from yeek.engine import MODES, Engine, free_ram_gb

SAMPLES = Path(__file__).resolve().parent.parent / "spike" / "samples"


class RealModels(unittest.TestCase):
    def test_every_mode_matches_the_known_answer(self):
        engine = Engine()
        photo = Image.open(SAMPLES / "sample.png").convert("RGB")
        truth = np.asarray(Image.open(SAMPLES / "sample_truth.png")) > 127
        for mode in MODES:
            with self.subTest(mode):
                if free_ram_gb() < MODES[mode].free_ram_gb:
                    self.skipTest(f"{mode} needs {MODES[mode].free_ram_gb:.0f} GB of free RAM, {free_ram_gb():.1f} GB is free")
                engine.prepare(mode)
                start = time.perf_counter()
                steps = []
                engine.report = lambda stage, value=None: steps.append((value, time.perf_counter() - start))
                out = engine.cutout(photo, mode)
                total = time.perf_counter() - start
                values = [value for value, _ in steps]
                self.assertEqual(values, sorted(values), "progress went backwards")
                self.assertGreater(len(values), 30)
                off = max(abs(value - when / total) for value, when in steps)
                pause = max(b - a for (_, a), (_, b) in zip(steps, steps[1:]))
                print(f"{mode}: {len(steps)} progress steps, at most {off:.0%} off, "
                      f"longest pause {pause:.2f}s", file=sys.stderr)
                kept = np.asarray(out.image)[..., 3] > 127
                overlap = (kept & truth).sum() / (kept | truth).sum()
                print(f"{mode}: overlap {overlap:.4f}, {time.perf_counter() - start:.1f}s", file=sys.stderr)
                self.assertEqual((out.used, out.image.size), (mode, photo.size))
                self.assertGreater(overlap, 0.93)


if __name__ == "__main__":
    unittest.main()
