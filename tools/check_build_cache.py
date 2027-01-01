"""Proves rapides de la cache. No toquen els artefactes del joc."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_cache as cache


class BuildCacheTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        change = patch.object(cache, "CACHE", root / "cache")
        change.start()
        self.addCleanup(change.stop)
        cache.begin(False)
        self.addCleanup(cache.begin, False)
        self.src = root / "code.c"
        self.src.write_bytes(b"old")
        self.rel = root / "code.rel"
        self.rel.write_bytes(b"rel")
        self.lst = root / "code.lst"
        self.lst.write_bytes(b"lst")
        self.step().done()

    def step(self, option="release"):
        return cache.Step([self.rel, self.lst], [self.src], ["cc", option])

    def test_content_and_recipe(self):
        old = self.src.stat().st_mtime_ns
        os.utime(self.src, ns=(old, old + 10_000_000_000))
        self.assertTrue(self.step().fresh())
        self.assertFalse(self.step("debug").fresh())
        self.src.write_bytes(b"new")
        os.utime(self.src, ns=(old, old))
        self.assertFalse(self.step().fresh())
        self.src.unlink()
        self.assertFalse(self.step().fresh())

    def test_all_outputs_and_metadata(self):
        self.lst.unlink()
        self.assertFalse(self.step().fresh())
        self.lst.write_bytes(b"lst")
        self.rel.write_bytes(b"bad")
        self.assertFalse(self.step().fresh())
        self.rel.write_bytes(b"rel")
        self.step().key.write_bytes(b"{")
        self.assertFalse(self.step().fresh())

    def test_interruption_and_change_during_compilation(self):
        self.src.write_bytes(b"edit")
        started = self.step()
        self.assertFalse(started.fresh())
        self.rel.write_bytes(b"partial")
        self.assertFalse(self.step().fresh())
        self.src.write_bytes(b"second edit")
        self.rel.write_bytes(b"compiled first edit")
        started.done()
        self.assertFalse(self.step().fresh())

    def test_force_ignores_old_build_only(self):
        cache.begin(True)
        self.assertFalse(self.step().fresh())
        self.step().done()
        self.assertTrue(self.step().fresh())
        cache.begin(True)
        self.assertFalse(self.step().fresh())

    def test_zx0_mode_and_recovery(self):
        data = bytes(range(32)) * 4
        def compress(quick=True):
            return cache.compress(data, classic=True, quick=quick)
        expected = compress()
        self.assertEqual(expected, compress())
        self.assertEqual(cache.counts["zx0"], 1)
        blob, = (cache.CACHE / "zx0").iterdir()
        blob.write_bytes(b"bad")
        self.assertEqual(expected, compress())
        self.assertEqual(cache.counts["zx0"], 2)
        compress(False)
        self.assertEqual(cache.counts["zx0"], 3)
        cache.begin(True)
        self.assertEqual(expected, compress())
        self.assertEqual(cache.counts["zx0"], 1)


if __name__ == "__main__":
    unittest.main()
