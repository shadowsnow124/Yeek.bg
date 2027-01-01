import io
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFilter

from yeek import images


def encode(image, kind="PNG", **options):
    out = io.BytesIO()
    image.save(out, kind, **options)
    return out.getvalue()


class OpenPhoto(unittest.TestCase):
    def test_rotation_tag_is_applied(self):
        exif = Image.Exif()
        exif[274] = 6
        photo = images.open_photo(encode(Image.new("RGB", (40, 20), "red"), "JPEG", exif=exif), "a.jpg")
        self.assertEqual(photo.size, (20, 40))

    def test_transparent_parts_become_white(self):
        photo = images.open_photo(encode(Image.new("RGBA", (4, 4), (0, 0, 0, 0))), "a.png")
        self.assertEqual(photo.getpixel((0, 0)), (255, 255, 255))

    def test_palette_transparency(self):
        image = Image.new("P", (4, 4), 0)
        image.putpalette([10, 20, 30, 200, 0, 0])
        photo = images.open_photo(encode(image, transparency=0), "a.png")
        self.assertEqual(photo.getpixel((0, 0)), (255, 255, 255))

    def test_16_bit_gray_keeps_brightness(self):
        image = Image.fromarray(np.full((4, 4), 32768, dtype=np.uint16))
        self.assertAlmostEqual(images.open_photo(encode(image), "a.png").getpixel((0, 0))[0], 128, delta=1)

    def test_srgb_profile_changes_nothing(self):
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        photo = images.open_photo(encode(Image.new("RGB", (4, 4), (200, 90, 30)), icc_profile=profile), "a.png")
        for got, want in zip(photo.getpixel((0, 0)), (200, 90, 30)):
            self.assertAlmostEqual(got, want, delta=1)

    def test_cmyk_and_broken_profile_still_open(self):
        self.assertEqual(images.open_photo(encode(Image.new("CMYK", (4, 4)), "JPEG"), "a.jpg").mode, "RGB")
        data = encode(Image.new("RGB", (4, 4), "red"), icc_profile=b"not a profile")
        self.assertEqual(images.open_photo(data, "a.png").getpixel((0, 0)), (255, 0, 0))

    def test_palette_pictures_get_their_color_profile(self):
        data = encode(Image.new("RGB", (4, 4), "red").quantize(4), icc_profile=b"any")
        with mock.patch.object(images.ImageCms, "ImageCmsProfile"), \
                mock.patch.object(images.ImageCms, "profileToProfile", side_effect=lambda im, *a, **k: im) as convert:
            images.open_photo(data, "a.png")
        self.assertEqual(convert.call_args.args[0].mode, "RGB")

    def test_unusable_files_are_named(self):
        good = encode(Image.effect_noise((200, 200), 50).convert("RGB"), "JPEG")
        for data in (b"", b"hello", good[:len(good) // 2]):
            with self.assertRaisesRegex(images.PhotoError, "notes.txt"):
                images.open_photo(data, "notes.txt")

    def test_huge_picture_is_refused(self):
        data = encode(Image.new("1", (10000, 9000)))
        with self.assertRaisesRegex(images.PhotoError, "too large"):
            images.open_photo(data, "big.png")


class ZoomBox(unittest.TestCase):
    def mask(self, box):
        mask = Image.new("L", (1000, 800), 0)
        if box:
            ImageDraw.Draw(mask).rectangle(box, fill=255)
        return mask

    def test_small_subject(self):
        left, top, right, bottom = images.zoom_box(self.mask((400, 300, 499, 399)))
        self.assertTrue(370 <= left < 400 and 270 <= top < 300 and 500 < right <= 530 and 400 < bottom <= 430)

    def test_stays_inside_the_photo(self):
        self.assertEqual(images.zoom_box(self.mask((0, 0, 99, 99)))[:2], (0, 0))

    def test_large_or_missing_subject(self):
        self.assertIsNone(images.zoom_box(self.mask((20, 20, 980, 780))))
        self.assertIsNone(images.zoom_box(self.mask(None)))


class CleanEdges(unittest.TestCase):
    def setUp(self):
        alpha = Image.new("L", (300, 200), 0)
        ImageDraw.Draw(alpha).ellipse((80, 30, 220, 170), fill=255)
        self.alpha = alpha.filter(ImageFilter.GaussianBlur(4))
        self.photo = Image.composite(Image.new("RGB", alpha.size, (200, 60, 40)),
                                     Image.new("RGB", alpha.size, (0, 255, 0)), self.alpha)

    def test_green_spill_is_reduced(self):
        out = np.asarray(images.clean_edges(self.photo, self.alpha)).astype(int)
        edge = (out[..., 3] > 60) & (out[..., 3] < 200)
        before = np.abs(np.asarray(self.photo).astype(int)[edge] - (200, 60, 40)).mean()
        after = np.abs(out[..., :3][edge] - (200, 60, 40)).mean()
        self.assertLess(after, before / 4)

    def test_solid_pixels_are_untouched_and_clear_ones_empty(self):
        out = np.asarray(images.clean_edges(self.photo, self.alpha))
        solid, clear = out[..., 3] == 255, out[..., 3] == 0
        self.assertTrue((out[..., :3][solid] == np.asarray(self.photo)[solid]).all())
        self.assertTrue((out[..., :3][clear] == 0).all())

    def test_tiny_photo(self):
        out = images.clean_edges(Image.new("RGB", (1, 3), "red"), Image.new("L", (1, 3), 128))
        self.assertEqual(out.size, (1, 3))

    def test_backgrounds_keep_the_size(self):
        cut = images.clean_edges(self.photo, self.alpha)
        on_color = images.add_background(cut, color="102030")
        self.assertEqual((on_color.size, on_color.getpixel((0, 0))), (cut.size, (16, 32, 48)))
        on_picture = images.add_background(cut, picture=Image.new("RGB", (50, 90), "blue"))
        self.assertEqual((on_picture.size, on_picture.getpixel((0, 0))), (cut.size, (0, 0, 255)))
        self.assertIs(images.add_background(cut), cut)


if __name__ == "__main__":
    unittest.main()
