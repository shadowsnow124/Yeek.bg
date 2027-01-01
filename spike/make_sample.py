"""THROWAWAY: draw a test picture with a known correct mask (no download needed)."""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent / "samples"
OUT.mkdir(exist_ok=True)
random.seed(7)
W, H = 2400, 1800


def subject(draw, body, detail, eye):
    """A furry round creature with whiskers."""
    cx, cy, r = 1200, 950, 480
    for _ in range(2600):
        a = random.uniform(0, 2 * math.pi)
        length = random.uniform(20, 80)
        b = a + random.uniform(-0.05, 0.05)
        draw.line([(cx + math.cos(a) * (r - 30), cy + math.sin(a) * (r - 30)),
                   (cx + math.cos(b) * (r + length), cy + math.sin(b) * (r + length))],
                  fill=body, width=4)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=body)
    for s in (-1, 1):
        draw.polygon([(cx + s * 420, cy - 260), (cx + s * 400, cy - 660), (cx + s * 130, cy - 450)], fill=body)
        draw.ellipse([cx + s * 180 - 55, cy - 160, cx + s * 180 + 55, cy - 30], fill=eye)
        for k in (-60, 0, 60):
            draw.line([(cx + s * 120, cy + 90 + k // 3), (cx + s * 680, cy + 90 + k * 2)], fill=detail, width=5)
    draw.polygon([(cx - 45, cy + 40), (cx + 45, cy + 40), (cx, cy + 95)], fill=eye)


photo = Image.new("RGB", (W, H), (120, 165, 150))
d = ImageDraw.Draw(photo)
for _ in range(160):
    x, y, s = random.randint(0, W), random.randint(0, H), random.randint(60, 260)
    d.ellipse([x, y, x + s, y + s], fill=tuple(random.randint(70, 190) for _ in range(3)))
photo = photo.filter(ImageFilter.GaussianBlur(45))

state = random.getstate()
subject(ImageDraw.Draw(photo), (225, 130, 70), (250, 245, 235), (30, 25, 25))
random.setstate(state)
truth = Image.new("L", (W, H), 0)
subject(ImageDraw.Draw(truth), 255, 255, 255)

photo.save(OUT / "sample.png")
truth.save(OUT / "sample_truth.png")
print("wrote", OUT)
