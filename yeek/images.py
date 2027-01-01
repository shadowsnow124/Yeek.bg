"""Everything done to pictures outside the model.

clean_edges uses PyTorch, so it may only run on the main thread. The rest may run on any.
"""
import io

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageCms, ImageOps

MAX_PIXELS = 80_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

# The zoomed-in second pass is skipped when the subject already fills this much of the photo.
ZOOM_MAX_AREA = 0.7
ZOOM_MARGIN = 0.12
# Background colors are estimated on a copy no larger than this.
CLEAN_SIZE = 2048


class PhotoError(Exception):
    """The file cannot be used. The message is shown to the user."""


def open_photo(data: bytes, name: str) -> Image.Image:
    """Decode a file into an upright sRGB picture."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > MAX_PIXELS:
                raise PhotoError(f"{name} is too large. The limit is {MAX_PIXELS // 1_000_000} megapixels.")
            profile = image.info.get("icc_profile")
            image.load()
            image = ImageOps.exif_transpose(image)
            return _to_rgb(image, profile)
    except PhotoError:
        raise
    except Image.DecompressionBombError:
        raise PhotoError(f"{name} is too large. The limit is {MAX_PIXELS // 1_000_000} megapixels.") from None
    except MemoryError:
        raise PhotoError(f"There isn't enough memory to open {name}. Close some programs and try again.") from None
    except Exception:  # Pillow raises many types for damaged files
        raise PhotoError(f"{name} can't be opened. It may be damaged, or not a picture.") from None


def _to_rgb(image: Image.Image, profile: bytes | None) -> Image.Image:
    if image.mode.startswith("I;16"):
        image = Image.fromarray((np.asarray(image).astype(np.uint16) >> 8).astype(np.uint8))
    elif image.mode in ("I", "F"):
        values = np.asarray(image).astype(np.float64)
        top = 65535 if values.max() > 255 else 255
        image = Image.fromarray((values.clip(0, top) * (255 / top)).astype(np.uint8))

    alpha = None
    if image.mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        alpha = rgba.getchannel("A")
        image = rgba.convert("RGB")
    elif image.mode == "P":
        image = image.convert("RGB")

    if profile and image.mode in ("RGB", "CMYK", "L"):
        try:
            source = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            image = ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass  # a broken profile: use the plain colors
    image = image.convert("RGB")

    if alpha is not None:
        image = Image.composite(image, Image.new("RGB", image.size, "white"), alpha)
    image.info.clear()
    return image


def zoom_box(mask: Image.Image) -> tuple[int, int, int, int] | None:
    """The area around the subject, or None when zooming in would not help."""
    kept = np.asarray(mask) > 25
    rows, columns = np.flatnonzero(kept.any(axis=1)), np.flatnonzero(kept.any(axis=0))
    if not len(rows):
        return None
    left, right, top, bottom = columns[0], columns[-1] + 1, rows[0], rows[-1] + 1
    margin = int(ZOOM_MARGIN * max(right - left, bottom - top)) + 8
    box = (max(0, int(left) - margin), max(0, int(top) - margin),
           min(mask.width, int(right) + margin), min(mask.height, int(bottom) + margin))
    area = (box[2] - box[0]) * (box[3] - box[1])
    return None if area > ZOOM_MAX_AREA * mask.width * mask.height else box


def _blur(x: torch.Tensor, radius: int) -> torch.Tensor:
    height, width = x.shape[-2:]
    down, across = min(radius, height - 1), min(radius, width - 1)
    x = F.avg_pool2d(x, (2 * down + 1, 1), 1, (down, 0), count_include_pad=False)
    return F.avg_pool2d(x, (1, 2 * across + 1), 1, (0, across), count_include_pad=False)


def _estimate_colors(photo: Image.Image, alpha: Image.Image, device: str):
    """Guess the subject's and the background's own color near every pixel.

    Blur-fusion foreground estimation (Forte, 2021), the method BiRefNet's authors use.
    """
    scale = min(1.0, CLEAN_SIZE / max(photo.size))
    size = (max(1, round(photo.width * scale)), max(1, round(photo.height * scale)))
    small = np.array(photo.resize(size, Image.Resampling.BOX), dtype=np.float32) / 255
    small_alpha = np.array(alpha.resize(size, Image.Resampling.BOX), dtype=np.float32) / 255
    image = torch.from_numpy(small).permute(2, 0, 1)[None].to(device)
    a = torch.from_numpy(small_alpha)[None, None].to(device)

    front, back = image, image
    for radius in (45, 3):
        near = _blur(a, radius)
        front_guess = _blur(front * a, radius) / (near + 1e-5)
        back = _blur(back * (1 - a), radius) / ((1 - near) + 1e-5)
        front = (front_guess + a * (image - a * front_guess - (1 - a) * back)).clamp(0, 1)

    def picture(x):
        values = (x[0].permute(1, 2, 0).clamp(0, 1) * 255).round().byte().cpu().numpy()
        return Image.fromarray(values).resize(photo.size, Image.Resampling.BILINEAR)

    return picture(front), picture(back)


@torch.inference_mode()
def clean_edges(photo: Image.Image, alpha: Image.Image, device: str = "cpu") -> Image.Image:
    """Join photo and mask, removing background color from half-transparent edge pixels."""
    # Push almost-clear to clear and almost-solid to solid, which removes faint haze.
    alpha = alpha.point([min(255, max(0, round((v - 5) * 255 / 245))) for v in range(256)])
    a = np.asarray(alpha)
    colors = np.array(photo)
    edge = (a > 0) & (a < 255)
    if edge.any():
        front, back = _estimate_colors(photo, alpha, device)
        f = np.asarray(front)[edge].astype(np.float32)
        b = np.asarray(back)[edge].astype(np.float32)
        part = (a[edge].astype(np.float32) / 255)[:, None]
        fixed = f + part * (colors[edge].astype(np.float32) - part * f - (1 - part) * b)
        colors[edge] = fixed.round().clip(0, 255).astype(np.uint8)
    colors[a == 0] = 0  # do not leave the old background hidden in the file
    return Image.fromarray(np.dstack([colors, a]))


def add_background(cutout: Image.Image, color: str | None = None,
                   picture: Image.Image | None = None) -> Image.Image:
    """Put the cut-out on a color ("RRGGBB") or on a picture that fills the frame."""
    if picture is not None:
        base = ImageOps.fit(picture, cutout.size, Image.Resampling.LANCZOS)
    elif color is not None:
        base = Image.new("RGB", cutout.size, f"#{color}")
    else:
        return cutout
    base.paste(cutout, (0, 0), cutout)
    return base


def to_png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=3)
    return out.getvalue()


def to_jpeg(image: Image.Image, longest: int | None = None) -> bytes:
    if longest and max(image.size) > longest:
        image = image.copy()
        image.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92, subsampling=0)
    return out.getvalue()
