#!/usr/bin/env python3
"""Issue #99 单元测试：SSL 证书校验恢复 + 下载失败容错。"""
import io
import os
import ssl
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

import search_images_fast as sif


class TestSSLContext(unittest.TestCase):
    def test_no_cert_none_in_source(self):
        with open(os.path.join(SCRIPT_DIR, "search_images_fast.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("ssl.CERT_NONE", src)
        self.assertNotIn("check_hostname = False", src)

    def test_ssl_ctx_enforces_verification(self):
        self.assertEqual(sif.SSL_CTX.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(sif.SSL_CTX.check_hostname)


class TestDownloadTolerance(unittest.TestCase):
    def _run(self, exc):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.jpg")
            with mock.patch.object(sif.urllib.request, "urlopen", side_effect=exc):
                return sif.download_and_validate("https://bad.example.com/a.jpg", path)

    def test_ssl_verification_error_skipped(self):
        r = self._run(ssl.SSLCertVerificationError("certificate verify failed"))
        self.assertFalse(r[0])
        self.assertIsNone(r[1])

    def test_urlerror_skipped(self):
        import urllib.error
        r = self._run(urllib.error.URLError("timed out"))
        self.assertFalse(r[0])
        self.assertIsNone(r[1])

    def test_valid_image_downloads(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("PIL not installed")
        buf = io.BytesIO()
        img = Image.new("RGB", (500, 400))
        px = img.load()
        for y in range(400):
            for x in range(0, 500, 7):
                px[x, y] = ((x * 13 + y * 7) % 256, (x * 3 + y) % 256, (x + y) % 256)
        img.save(buf, "JPEG", quality=92)
        data = buf.getvalue()

        class FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self):
                return data

        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ok.jpg")
            with mock.patch.object(sif.urllib.request, "urlopen", return_value=FakeResp()):
                ok, fp, info = sif.download_and_validate("https://good.example.com/a.jpg", path)
            self.assertTrue(ok, info)
            self.assertEqual(fp, path)
            self.assertTrue(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
