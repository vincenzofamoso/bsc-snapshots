"""Offline regression coverage for the snapshot checksum CLI."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "dist" / "fetch-snapshot.sh"


class ChecksumTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.good = b"snapshot fixture\n"
        self.download = self.root / "fixture.bin"
        self.source = self.root / "source.bin"
        self.source.write_bytes(self.good)
        self.marker = self.root / "downloaded"
        self.csv = self.root / "fixture.csv"
        self.csv.write_text(
            "filename,url,md5,size\nfixture.bin,https://example.invalid/fixture.bin,"
            + hashlib.md5(self.good).hexdigest() + ",17\n"
        )
        aria = self.bin / "aria2c"
        aria.write_text('#!/bin/sh\ncp "$FIXTURE_SOURCE" "$FIXTURE_OUTPUT"\ntouch "$FIXTURE_MARKER"\n')
        aria.chmod(0o700)
        self.env = {
            **os.environ,
            "PATH": str(self.bin) + os.pathsep + os.environ["PATH"],
            "FIXTURE_SOURCE": str(self.source),
            "FIXTURE_OUTPUT": str(self.download),
            "FIXTURE_MARKER": str(self.marker),
        }

    def run_cli(self, *flags):
        return subprocess.run(
            ["bash", str(SCRIPT), "-d", "-D", str(self.root), *flags, str(self.csv)],
            env=self.env, capture_output=True, text=True, timeout=10,
        )

    def test_default_reuses_verified_download(self):
        self.download.write_bytes(self.good)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already downloaded and verified", result.stdout)
        self.assertFalse(self.marker.exists())

    def test_default_replaces_corrupt_download(self):
        self.download.write_bytes(b"corrupt")
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MD5 mismatch", result.stdout)
        self.assertEqual(self.download.read_bytes(), self.good)
        self.assertTrue(self.marker.exists())

    def test_legacy_checksum_flag_still_verifies(self):
        self.download.write_bytes(b"corrupt")
        result = self.run_cli("-c")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.marker.exists())

    def test_explicit_opt_out_preserves_existing_file(self):
        self.download.write_bytes(b"corrupt")
        result = self.run_cli("--no-checksum")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.download.read_bytes(), b"corrupt")
        self.assertFalse(self.marker.exists())

    def test_failed_new_download_verification_is_fatal(self):
        self.source.write_bytes(b"corrupt")
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MD5 verification failed", result.stdout)


if __name__ == "__main__":
    unittest.main()
