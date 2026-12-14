"""Regression tests for Windows distribution preflight checks."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))
import build_preflight


@unittest.skipUnless(os.name == 'nt', 'Windows-only preflight checks')
class BuildPreflightTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='test_preflight_'))
        self.product = self.root / 'dist' / 'ebook2mp4'
        self.product.mkdir(parents=True)
        (self.product / 'ebook2mp4.exe').write_bytes(b'stub')
        (self.product / '_internal').mkdir()
        (self.product / '_internal' / 'lib.dll').write_bytes(b'dll')

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_explorer_directory_watcher_does_not_block_preflight(self):
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.CreateFileW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        # Explorer views folders with FILE_LIST_DIRECTORY (1) and FILE_SHARE_R|W|D (7).
        handle = kernel32.CreateFileW(str(self.product), 1, 7, None, 3, 0x02000000, None)
        self.assertNotEqual(handle, wintypes.HANDLE(-1).value)
        try:
            build_preflight.check_distribution(self.root)
        finally:
            kernel32.CloseHandle(handle)

    def test_process_cwd_in_distribution_still_blocks_preflight(self):
        proc = subprocess.Popen(
            [sys.executable, '-c', 'import time; time.sleep(10)'],
            cwd=str(self.product),
        )
        try:
            time.sleep(0.2)
            with self.assertRaises(RuntimeError) as ctx:
                build_preflight.check_distribution(self.root)
            self.assertIn(str(self.product), str(ctx.exception))
        finally:
            proc.kill()
            proc.wait(timeout=5)

    def test_open_file_inside_distribution_still_blocks_preflight(self):
        target = self.product / '_internal' / 'lib.dll'
        with target.open('rb'):
            with self.assertRaises(RuntimeError) as ctx:
                build_preflight.check_distribution(self.root)
            self.assertIn(str(target), str(ctx.exception))


if __name__ == '__main__':
    unittest.main()
