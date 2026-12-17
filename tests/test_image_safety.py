"""Tests for the handling of third-party images and downloads.

Run with: python -m unittest discover -s tests
No network access and no API keys needed.
"""
import http.server
import io
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "flaws"))

from PIL import Image  # noqa: E402

from color_extractor import DEFAULT_COLORS, MAX_PIXELS, extract_dominant_color  # noqa: E402
from net import ResponseTooLarge, fetch_limited  # noqa: E402

RED = (200, 40, 40)


class ExtractDominantColorTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def path(self, name):
        return os.path.join(self.dir.name, name)

    def test_common_formats_are_read(self):
        for fmt, ext in [("JPEG", ".jpg"), ("PNG", ".png"), ("WEBP", ".webp"), ("GIF", ".gif")]:
            with self.subTest(fmt=fmt):
                p = self.path("ok" + ext)
                Image.new("RGB", (120, 90), RED).save(p, fmt)
                primary, _ = extract_dominant_color(p)
                self.assertNotEqual(primary, DEFAULT_COLORS[0])
                r, g, b = (int(primary[i:i + 2], 16) for i in (1, 3, 5))
                self.assertGreater(r, 150)
                self.assertLess(g, 90)

    def test_truncated_jpeg_falls_back(self):
        buf = io.BytesIO()
        Image.new("RGB", (400, 400), RED).save(buf, "JPEG")
        p = self.path("truncated.jpg")
        Path(p).write_bytes(buf.getvalue()[:300])
        self.assertEqual(extract_dominant_color(p), DEFAULT_COLORS)

    def test_other_format_with_image_extension_is_refused(self):
        p = self.path("really_a_bmp.jpg")
        Image.new("RGB", (50, 50), RED).save(p, "BMP")
        self.assertEqual(extract_dominant_color(p), DEFAULT_COLORS)

    def test_text_file_with_image_extension_is_refused(self):
        p = self.path("not_an_image.png")
        Path(p).write_text("<html>this is not an image</html>")
        self.assertEqual(extract_dominant_color(p), DEFAULT_COLORS)

    def test_image_above_pixel_limit_is_refused(self):
        # Between MAX_PIXELS and twice that, Pillow only warns: our own check refuses it.
        side = int((MAX_PIXELS * 1.4) ** 0.5)
        p = self.path("large.png")
        Image.new("1", (side, side)).save(p, "PNG")
        self.assertLess(os.path.getsize(p), 200_000)
        self.assertEqual(extract_dominant_color(p), DEFAULT_COLORS)

    def test_decompression_bomb_is_refused(self):
        # Above twice MAX_PIXELS Pillow raises DecompressionBombError on open.
        side = int((MAX_PIXELS * 2.5) ** 0.5)
        p = self.path("bomb.png")
        Image.MAX_IMAGE_PIXELS = None  # only to create the file
        try:
            Image.new("1", (side, side)).save(p, "PNG")
        finally:
            Image.MAX_IMAGE_PIXELS = MAX_PIXELS
        self.assertLess(os.path.getsize(p), 300_000)
        self.assertEqual(extract_dominant_color(p), DEFAULT_COLORS)

    def test_file_above_size_limit_is_refused(self):
        p = self.path("huge.jpg")
        with open(p, "wb") as f:
            f.truncate(11 * 1024 * 1024)
        self.assertEqual(extract_dominant_color(p), DEFAULT_COLORS)


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        size = int(self.path.strip("/") or 0)
        self.send_response(200)
        if "nolength" not in self.headers.get("X-Test", ""):
            self.send_header("Content-Length", str(size))
        self.end_headers()
        try:
            self.wfile.write(b"x" * size)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


class FetchLimitedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_small_body_is_returned(self):
        r, body = fetch_limited(f"{self.base}/1000", 5000, 5)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(body), 1000)

    def test_declared_length_over_limit_is_refused(self):
        with self.assertRaises(ResponseTooLarge):
            fetch_limited(f"{self.base}/10000", 5000, 5)

    def test_undeclared_length_over_limit_is_refused(self):
        with self.assertRaises(ResponseTooLarge):
            fetch_limited(f"{self.base}/200000", 5000, 5, headers={"X-Test": "nolength"})


if __name__ == "__main__":
    unittest.main()
