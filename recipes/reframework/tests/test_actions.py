"""Exercise the standalone Python commands with synthetic release archives."""
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
spec = importlib.util.spec_from_file_location('update', SCRIPTS / 'update.py')
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


class ActionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.game = self.home / 'Game 日本語'
        self.game.mkdir()
        self.exe = self.game / 'game.EXE'
        self.exe.touch()
        self.dll = self.game / 'dinput8.dll'
        self.cache = self.home / 'cache'
        self.version = self.cache / 'v1'
        environment = patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                                 REFRAMEWORK_CACHE_DIR=str(self.cache))
        environment.start()
        self.addCleanup(environment.stop)

    def download(self, url, output=None):
        if output is None:
            self.assertEqual(url, update.RELEASES + '/latest')
            return update.RELEASES + '/tag/v1/?source=test'
        self.assertEqual(url, update.RELEASES + '/download/v1/REFramework.zip')
        with zipfile.ZipFile(output, 'w') as archive:
            archive.writestr('dinput8.dll', b'fixture')
            archive.writestr('../outside', b'ignored')

    def test_versioned_cache_reuses_then_repairs_archive(self):
        with patch.object(update, 'request', side_effect=self.download) as fetch:
            update.action([str(self.exe)], None)
            self.assertEqual(self.dll.read_bytes(), b'fixture')
            self.assertEqual(fetch.call_count, 2)
            self.dll.unlink()
            update.action([str(self.game)], None)
            self.assertEqual(fetch.call_count, 3)
            cached = self.version / self.dll.name
            cached.unlink()
            update.action([str(self.exe)], None)
            self.assertEqual(fetch.call_count, 4)
            cached.unlink()
            (self.version / 'REFramework.zip').write_bytes(b'broken')
            update.action([str(self.exe)], None)
            self.assertEqual(fetch.call_count, 6)
            self.assertEqual(cached.read_bytes(), b'fixture')
            self.assertFalse(list(self.home.rglob('outside')))

    def test_repairs_corrupt_deflate_stream_in_valid_cached_zip(self):
        self.version.mkdir(parents=True)
        archive = self.version / update.ARCHIVE
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as package:
            package.writestr(self.dll.name, b'broken')
        # A reserved DEFLATE block type leaves the ZIP directory intact.
        data = bytearray(archive.read_bytes())
        data[30 + len(self.dll.name)] |= 0b110
        archive.write_bytes(data)
        with zipfile.ZipFile(archive) as package, self.assertRaises(zlib.error):
            package.read(self.dll.name)
        self.dll.write_bytes(b'original')
        with patch.object(update, 'request', side_effect=self.download) as fetch:
            update.action([str(self.game)], None)
            self.assertEqual(fetch.call_count, 2)
        self.assertEqual(self.dll.read_bytes(), b'fixture')
        with zipfile.ZipFile(archive) as package:
            self.assertEqual(package.read(self.dll.name), b'fixture')

    @unittest.skipUnless(os.name == 'posix', 'POSIX termination signals')
    def test_signal_during_staged_copy_preserves_game_cleans_up_and_logs_status(self):
        self.version.mkdir(parents=True)
        (self.version / self.dll.name).write_bytes(b'fixture')
        self.dll.write_bytes(b'original')
        probe = """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
import update
number = int(sys.argv.pop(1))
def interrupt(source, staged):
    staged.write_bytes(b'partial')
    os.kill(os.getpid(), number)
update.latest_version = lambda: 'v1'
update.shutil.copyfile = interrupt
sys.exit(update._run('reframework', 'update', update.action))
"""
        for number in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number):
                result = subprocess.run([sys.executable, '-IB', '-c', probe, str(SCRIPTS),
                                         str(int(number)), str(self.game)], timeout=10,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 128 + number, result.stdout + result.stderr)
                self.assertEqual(set(self.game.iterdir()), {self.dll, self.exe})
                self.assertEqual(self.dll.read_bytes(), b'original')
                logs = self.home / '.dlor/logs/reframework/update'
                self.assertIn(f'finished with exit status {128 + number}', max(logs.glob('*.log')).read_text())

    def test_invalid_archive_never_replaces_game_or_enters_cache(self):
        def incomplete(url, output=None):
            if output is None:
                return self.download(url)
            with zipfile.ZipFile(output, 'w') as archive:
                archive.writestr('dinput8.dll', b'')

        self.dll.write_bytes(b'original')
        with patch.object(update, 'request', side_effect=incomplete), self.assertRaises(ValueError):
            update.action([str(self.game)], None)
        self.assertEqual(self.dll.read_bytes(), b'original')
        self.assertEqual(list(self.version.iterdir()), [])

    def test_empty_game_path_never_uses_current_directory(self):
        with patch.object(update, 'request') as fetch, self.assertRaises(ValueError):
            update.action([''], None)
        fetch.assert_not_called()

    def test_uninstall_preserves_other_files_and_refuses_directories(self):
        def uninstall(status):
            result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPTS / 'uninstall.py'), str(self.exe)],
                                    capture_output=True, encoding='utf-8')
            self.assertEqual(result.returncode, status, result.stderr)
        self.dll.mkdir()
        uninstall(1)
        self.dll.rmdir()
        try:
            self.dll.symlink_to(self.exe)
        except OSError as error:
            if getattr(error, 'winerror', None) != 1314:
                raise
            self.dll.write_bytes(b'fixture')
        uninstall(0)
        uninstall(0)
        self.assertFalse(self.dll.is_symlink())
        self.assertTrue(self.exe.is_file())
        self.assertEqual(list(self.game.iterdir()), [self.exe])


if __name__ == '__main__':
    unittest.main()
