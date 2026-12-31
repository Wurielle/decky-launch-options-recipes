"""Offline Windows console tests. Only the optional, pinned 7zr fixture runs."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
    import artifacts
    import installer
    import nightly


def sha(data):
    return hashlib.sha256(data).hexdigest()


def response(data):
    stream = io.BytesIO(data)
    stream.headers = {'Content-Length': str(len(data))}
    return stream


class WindowsConsoleTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.cache = self.home / '.dlor/cache/dlor-optiscaler/artifacts'
        self.game = self.home / 'Game'
        self.game.mkdir()
        self.downloads = json.loads((SCRIPTS / 'downloads.json').read_bytes())['downloads']
        self.pin = self.downloads['7zip-windows']
        stack.enter_context(patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                                       OPTISCALER_CACHE_DIR=str(self.home / 'legacy')))
        stack.enter_context(patch.object(artifacts, 'GAME_ROOT', self.game))
        stack.enter_context(patch.object(artifacts, 'DOWNLOADS', self.downloads))
        stack.enter_context(patch('socket.create_connection', side_effect=AssertionError('unexpected network')))
        self.discover = artifacts._installed_windows_files
        self.installed = stack.enter_context(patch.object(artifacts, '_installed_windows_files', return_value=None))
        self.fetch = stack.enter_context(patch.object(artifacts, '_open'))

    def fixture(self):
        data = b'standalone console fixture'
        self.pin.update(size=len(data), sha256=sha(data))
        self.fetch.side_effect = lambda url: response(data)
        return data

    def test_pinned_concurrent_bootstrap_and_offline_reuse(self):
        data = self.fixture()

        def acquire(_):
            with artifacts._windows_sevenzip(self.cache) as tool:
                self.assertEqual(tool.read_bytes(), data)
                self.assertEqual(list(tool.parent.iterdir()), [tool])
                return tool

        with ThreadPoolExecutor(max_workers=3) as pool:
            paths = list(pool.map(acquire, range(3)))
        self.assertEqual(len(set(paths)), 3)
        self.assertFalse(any(path.exists() for path in paths))
        self.fetch.assert_called_once_with(self.pin['url'])
        self.fetch.side_effect = AssertionError('warm cache fetched')
        cached, = self.cache.rglob('7zr.exe')
        cached.with_name('7z.dll').write_bytes(b'untrusted')
        acquire(None)
        cached.write_bytes(b'?' * len(data))
        self.fetch.side_effect = lambda url: response(data)
        acquire(None)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(cached.read_bytes(), data)

    def test_corruption_and_missing_pin_fail_before_execution(self):
        data = self.fixture()
        with artifacts._windows_sevenzip(self.cache):
            pass
        cached, = self.cache.rglob('7zr.exe')
        cached.write_bytes(b'?' * len(data))
        with patch.object(artifacts.subprocess, 'Popen', side_effect=AssertionError('executed untrusted code')):
            for bad in (b'?' * len(data), data[:-1]):
                self.fetch.side_effect = lambda url: response(bad)
                with self.assertRaises(artifacts.ArtifactError), artifacts._windows_sevenzip(self.cache):
                    self.fail('accepted corrupt console')
            self.fetch.side_effect = OSError('offline')
            with self.assertRaisesRegex(OSError, 'offline'), artifacts._windows_sevenzip(self.cache):
                self.fail('accepted missing console')
            self.assertFalse(list(self.cache.rglob('.partial-*')))
            self.fetch.side_effect = AssertionError('must never query latest')
            for missing in (None, {}):
                with patch.object(artifacts, 'DOWNLOADS', missing), self.assertRaises(artifacts.ArtifactError):
                    artifacts._windows_pin()

    def test_existing_console_needs_matching_dll_and_must_be_outside_game(self):
        self.fixture()
        self.fetch.side_effect = AssertionError('should use the installed pair')
        self.installed.side_effect = self.discover
        local = self.home / 'console'
        local.mkdir()
        exe, dll = b'fixture exe', b'fixture dll'
        (local / '7z.exe').write_bytes(exe)
        (local / '7z.dll').write_bytes(dll)
        (local / 'other.dll').write_bytes(b'untrusted')
        (self.game / '7zr.exe').write_bytes(b'standalone console fixture')
        with patch.object(artifacts, '_WINDOWS_PAIRS', {sha(exe): sha(dll)}), \
                patch.dict(os.environ, {'ProgramFiles': '', 'ProgramFiles(x86)': ''}), \
                patch.object(os, 'get_exec_path', return_value=[str(self.game), str(local)]):
            with artifacts._windows_sevenzip(self.cache) as tool:
                self.assertEqual(tool.name, '7z.exe')
                self.assertNotEqual(tool.parent, local)
                self.assertEqual({p.name for p in tool.parent.iterdir()}, {'7z.exe', '7z.dll'})
                if os.name == 'nt':
                    with artifacts._checked_windows_console(tool):
                        for file in tool.parent.iterdir():
                            with self.assertRaises(PermissionError):
                                file.write_bytes(b'changed')
            (local / '7z.dll').write_bytes(b'wrong version')
            self.assertIsNone(self.discover(artifacts._windows_pin()))
        with self.assertRaises(artifacts.ArtifactError), artifacts._windows_sevenzip(self.game):
            self.fail('accepted a console cache inside the game')

    @unittest.skipUnless(os.name == 'nt', 'Windows process checks')
    def test_recheck_executable_and_adjacent_dll_before_each_launch(self):
        self.fixture()
        with artifacts._sevenzip(self.cache) as tool, patch.object(artifacts, '_windows_tool') as run:
            extra = tool.with_name('7z.dll')
            extra.write_bytes(b'untrusted')
            with self.assertRaises(artifacts.ArtifactError):
                artifacts._run_tool([str(tool), 'l'], limit=10)
            extra.unlink()
            tool.write_bytes(b'changed')
            with self.assertRaises(artifacts.ArtifactError):
                artifacts._run_tool([str(tool), 'x'], limit=10)
            run.assert_not_called()

    @unittest.skipUnless(os.name == 'nt' and os.getenv('DLOR_TEST_7ZR'), 'set DLOR_TEST_7ZR to pinned 7zr.exe')
    def test_real_bcj2_install_and_legacy_nightly_share_one_console(self):
        data = Path(os.environ['DLOR_TEST_7ZR']).read_bytes()
        self.assertEqual((len(data), sha(data)), (self.pin['size'], self.pin['sha256']))
        source = self.home / 'source'
        nested = source / 'nested 日本語'
        nested.mkdir(parents=True)
        payload = b'\xe8\x03\x00\x00\x00BCJ2 test data\n' * 2048
        (nested / 'sample.txt').write_bytes(payload)
        (nested / 'empty.txt').touch()
        (source / 'OptiScaler.dll').write_bytes(b'synthetic only')
        archive = self.home / 'fixture.7z'
        with patch.object(artifacts, '_installed_windows_files', return_value={'7zr.exe': data}), \
                artifacts._sevenzip(self.cache) as tool:
            artifacts._run_tool([str(tool), 'a', '-t7z', '-m0=BCJ2', '-m1=LZMA2', str(archive),
                                 str(source / '*')], limit=65536)
            listing = artifacts._run_tool([str(tool), 'l', '-slt', '-ba', str(archive)], limit=65536)
            self.assertIn(b'Method = BCJ2', listing)
        package = archive.read_bytes()
        url = 'https://github.com/optiscaler/OptiScaler-nightly/releases/download/test/OptiScaler.7z'
        asset = dict(repository='optiscaler/OptiScaler-nightly', tag='test', name='OptiScaler.7z',
                     url=url, sha256=sha(package), size=len(package))
        metadata = json.dumps([{'tag_name': 'test', 'assets': [{
            'name': asset['name'], 'browser_download_url': url, 'digest': 'sha256:' + sha(package),
            'size': len(package)}]}]).encode()
        responses = {self.pin['url']: data, url: package,
                     'https://api.github.com/repos/optiscaler/OptiScaler-nightly/releases?per_page=20': metadata}
        self.fetch.side_effect = lambda address: response(responses[address])
        prepared = installer.cached_package(asset, self.cache)
        self.assertEqual((prepared / nested.name / 'sample.txt').read_bytes(), payload)
        self.assertEqual((prepared / nested.name / 'empty.txt').read_bytes(), b'')
        del responses[self.pin['url']]
        (self.game / 'OptiScaler.ini').write_bytes(b'original')
        (self.game / 'dxgi.dll').write_bytes(b'old')
        nightly.legacy_upgrade(self.game)
        self.assertEqual((self.game / 'dxgi.dll').read_bytes(), b'synthetic only')
        self.assertEqual((self.game / 'OptiScaler.ini').read_bytes(), b'original')
        self.assertEqual(sum(call.args[0] == self.pin['url'] for call in self.fetch.call_args_list), 1)
        self.assertFalse(list(self.home.rglob('.7zip-*')))
