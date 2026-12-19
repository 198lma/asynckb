import hashlib
from pathlib import Path
import tempfile
import unittest

from tools.release_wheels import write_checksums


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dist = Path(tmp.name)
        for minor in range(9, 15):
            tag = f'cp3{minor}'
            for platform in ('win_amd64',
                             'manylinux2014_x86_64.manylinux_2_17_x86_64'):
                wheel = f'asynckb-1.0-{tag}-{tag}-{platform}.whl'
                (self.dist / wheel).write_bytes(wheel.encode())

    def test_driver_wheels_only(self):
        write_checksums(self.dist, '1.0')
        manifest = self.dist / 'SHA256SUMS'
        lines = manifest.read_text().splitlines()
        self.assertEqual(len(lines), 12)
        for line in lines:
            checksum, name = line.split()
            expected = hashlib.sha256(name.encode()).hexdigest()
            self.assertEqual(checksum, expected)

    def test_separate_arm_build(self):
        for file in self.dist.glob('*win_amd64.whl'):
            file.unlink()
        for file in self.dist.glob('*.whl'):
            file.rename(file.with_name(file.name.replace('x86_64', 'aarch64')))
        with self.assertRaises(ValueError):
            write_checksums(self.dist, '1.0')
        write_checksums(self.dist, '1.0', arm64=True)
        lines = (self.dist / 'SHA256SUMS').read_text().splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(all('aarch64' in line for line in lines))

    def test_wrong_release_or_missing_target(self):
        with self.assertRaises(ValueError):
            write_checksums(self.dist, '1.1')
        next(self.dist.glob('*cp39-win*')).unlink()
        with self.assertRaises(ValueError):
            write_checksums(self.dist, '1.0')

    def test_reject_unexpected_assets_and_duplicate_target(self):
        for asset in ('asynckb-1.0.tar.gz', 'asynckb-1.0-cp39-cp39-win32.whl',
                      'asynckb-1.0-cp39-cp39-manylinux_2_17_x86_64.'
                      'manylinux2014_x86_64.whl'):
            with self.subTest(asset=asset):
                (self.dist / asset).touch()
                with self.assertRaises(ValueError):
                    write_checksums(self.dist, '1.0')
                (self.dist / asset).unlink()
