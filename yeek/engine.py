"""Runs the models. PyTorch crashes on background threads here, so main thread only."""
import ctypes
import gc
import itertools
import os
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Work offline, keep caches inside the project folder, and load weights on this thread:
# Python 3.15 with PyTorch 2.14.1 crashes when PyTorch runs on any other thread.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DEACTIVATE_ASYNC_LOAD"] = "1"
os.environ["HF_HOME"] = str(ROOT / ".cache" / "hf")

import numpy as np
import torch
from PIL import Image

from . import images


@dataclass(frozen=True)
class Mode:
    label: str
    model: str
    size: int
    free_ram_gb: float  # needed before starting
    # How far along one pass is, measured on this PC, after: the backbone's first and
    # second run, decoder block 2, the attention in block 1, and the last image block.
    steps: tuple[float, float, float, float, float]


MODES = {
    "fast": Mode("Fast", "BiRefNet_lite", 1024, 0, (.36, .47, .60, .79, .84)),
    "quality": Mode("Quality", "BiRefNet", 1024, 0, (.55, .68, .76, .87, .91)),
    # Max and Hair & fur need more than the GPU's 4 GB, so about 4 GB goes into normal RAM.
    "max": Mode("Max", "BiRefNet_HR", 2048, 5.0, (.19, .24, .26, .50, .85)),
    # The same model as Max, trained further on hair, fur and see-through things.
    "hair": Mode("Hair & fur", "BiRefNet_HR-matting", 2048, 5.0, (.19, .24, .26, .50, .85)),
}
# A card this large holds even the big models, so little normal RAM is needed.
BIG_GPU_GB = 9.0
# Without a GPU everything is in normal RAM, at twice the size. Estimated, not measured.
CPU_RAM_GB = 15.0
# Both passes must roughly agree on what the subject is, or the first one is kept.
MIN_AGREEMENT = 0.8

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class NoSubject(Exception):
    """Nothing to keep was found. The message is shown to the user."""


class NotEnoughMemory(Exception):
    """The mode cannot run now. The message is shown to the user."""


class NotDownloaded(Exception):
    """The mode's model is not on this PC. The message is shown to the user."""


@dataclass
class Cutout:
    image: Image.Image
    used: str
    note: str = ""
    loading: float = 0.0  # seconds spent getting the model into memory
    gpu_gb: float = 0.0  # the most GPU memory used at once


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
        (n, ctypes.c_ulonglong)
        for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                  "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")
    ]


def free_ram_gb() -> float:
    status = _MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return float("inf")
    return status.ullAvailPhys / 2**30


def _usable_gpu() -> bool:
    """PyTorch also lists cards that are too old for it, so try one small calculation."""
    if not torch.cuda.is_available():
        return False
    try:
        return (torch.ones(2, device="cuda") * 2).sum().item() == 4
    except torch.OutOfMemoryError:
        return True  # it works, but something else is using it now
    except RuntimeError:
        return False


def _out_of_memory(error: Exception) -> bool:
    return isinstance(error, (torch.OutOfMemoryError, MemoryError)) or "not enough memory" in str(error)


class Engine:
    def __init__(self):
        self.device = "cuda" if _usable_gpu() else "cpu"
        self._name = None
        self._model = None
        # Called as work goes on: ("loading", None) or ("cutting", 0 to 1).
        self.report = lambda stage, value=None: None
        self._span = (0.0, 1.0)  # the part of the whole job that the current pass covers
        self._reached = 0.0
        self._loading = 0.0

    def prepare(self, mode: str) -> None:
        """Load a mode's model, replacing the one in memory."""
        name = MODES[mode].model
        if self._name == name:
            return
        if not (ROOT / "models" / name / "model.safetensors").is_file():
            raise NotDownloaded(f"The {MODES[mode].label} model isn't on this PC yet. Run Setup.bat to download it, then try again.")
        start = time.perf_counter()
        self._unload()
        self.report("loading", None)
        from transformers import AutoModelForImageSegmentation
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        model = AutoModelForImageSegmentation.from_pretrained(
            str(ROOT / "models" / name), trust_remote_code=True, dtype=dtype)
        self._model = model.to(self.device).eval()
        self._add_marks(MODES[mode].steps)
        self._name = name
        self._loading += time.perf_counter() - start

    def _needed_ram_gb(self, mode: str) -> float:
        need = MODES[mode].free_ram_gb
        if not need:
            return 0
        if self.device == "cpu":
            return CPU_RAM_GB
        return 1.0 if torch.cuda.get_device_properties(0).total_memory / 2**30 >= BIG_GPU_GB else need

    def cutout(self, photo: Image.Image, mode: str) -> Cutout:
        need = self._needed_ram_gb(mode)
        free = free_ram_gb()
        if free < need:
            raise NotEnoughMemory(
                f"{MODES[mode].label} needs about {need:.0f} GB of free memory, and {free:.1f} GB is free. "
                "Close some programs, or use Quality.")
        self._loading = 0.0
        place = "GPU" if self.device == "cuda" else "PC"
        for attempt in (mode, mode, "fast"):
            try:
                image = self._cutout(photo, attempt)
            except NotDownloaded:
                if attempt == mode:
                    raise
                break  # no Fast to fall back on: memory is still the real problem
            except (MemoryError, RuntimeError) as error:
                if not _out_of_memory(error):
                    raise
                image = None
            if image is not None:
                note = "" if attempt == mode else (
                    f"The {place} ran out of memory for {MODES[mode].label}, so this was made with Fast.")
                used = torch.cuda.max_memory_reserved() / 2**30 if self.device == "cuda" else 0.0
                return Cutout(image, attempt, note, self._loading, used)
            self._unload()
        raise NotEnoughMemory(f"The {place} is out of memory. Close games or other heavy programs, then try again.")

    def _cutout(self, photo: Image.Image, mode: str) -> Image.Image:
        self.prepare(mode)
        if self.device == "cuda":
            torch.cuda.reset_peak_memory_stats()  # so the last model isn't counted
        settings = MODES[mode]
        try:
            self._start_pass(0.02, 0.6)
            mask = self._mask(photo, settings.size)
            kept = np.asarray(mask) > 127
            if kept.mean() < 0.0002:
                raise NoSubject(f"{settings.label} found no clear subject in this photo. Try another mode.")
            # When the subject is small in the photo, look again from closer up.
            box = images.zoom_box(mask)
            if box:
                self._start_pass(0.6, 0.9)
                closer = self._mask(photo.crop(box), settings.size)
                before, after = np.asarray(mask.crop(box)) > 127, np.asarray(closer) > 127
                if (before & after).sum() >= MIN_AGREEMENT * (before | after).sum():
                    mask = Image.new("L", photo.size, 0)
                    mask.paste(closer, box)
            self.report("cutting", 0.92)
            return images.clean_edges(photo, mask, self.device)
        finally:
            if self.device == "cuda" and settings.free_ram_gb:
                torch.cuda.empty_cache()  # give the borrowed RAM back to the PC

    def _start_pass(self, start: float, end: float) -> None:
        self._span, self._reached = (start, end), 0.0
        self.report("cutting", start)

    def _add_marks(self, steps) -> None:
        """Make the model say how far it is, by watching its parts finish."""
        first, second, deep, detail, last = steps

        def mark(part, *values):  # one value for each time the part runs in a pass
            calls = itertools.count()

            def finished(*_):
                if self.device == "cuda":
                    torch.cuda.synchronize()  # the GPU runs behind; wait so this is true
                self._reached = max(self._reached, values[next(calls) % len(values)])
                start, end = self._span
                self.report("cutting", start + (end - start) * self._reached)
            part.register_forward_hook(finished)

        def spread(parts, start, end):
            for i, part in enumerate(parts, 1):
                mark(part, start + (end - start) * i / len(parts))

        def leaves(part):
            return [p for p in part.modules() if not any(p.children())]

        decoder = self._model.decoder
        blocks = [block for layer in self._model.bb.layers for block in layer.blocks]
        for i, block in enumerate(blocks, 1):
            mark(block, first * i / len(blocks), first + (second - first) * i / len(blocks))
        spread([decoder.decoder_block4, decoder.decoder_block3, decoder.decoder_block2], second, deep)
        spread(leaves(decoder.decoder_block1.dec_att), deep, detail)
        spread(leaves(decoder.ipt_blk1), detail, last)
        mark(decoder.conv_out1, (last + 1) / 2)

    @torch.inference_mode()
    def _mask(self, photo: Image.Image, size: int) -> Image.Image:
        """Run the model once. Returns how much of each pixel to keep, at the photo's size."""
        small = np.asarray(photo.resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) / 255
        x = torch.from_numpy(((small - MEAN) / STD).transpose(2, 0, 1)[None])
        x = x.to(self.device, next(self._model.parameters()).dtype)
        mask = self._model(x)[-1].sigmoid().float().cpu()[0, 0].numpy()
        mask = (np.nan_to_num(mask) * 255).round().astype(np.uint8)
        return Image.fromarray(mask).resize(photo.size, Image.Resampling.BICUBIC)

    def _unload(self) -> None:
        self._model = None
        self._name = None
        gc.collect()
        if self.device == "cuda":
            torch.cuda.empty_cache()
