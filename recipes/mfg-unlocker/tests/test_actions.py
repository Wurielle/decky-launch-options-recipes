"""Exercise generated commands against synthetic game, release and home fixtures."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
PLUGIN = b'synthetic MFG payload'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package(data):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('MFGUnlocker.dll', data)
        archive.writestr('Only for games without DLSS/sl.interposer.dll', b'excluded')
        archive.writestr('nested/MFGUnlocker.dll', b'excluded')
    return buffer.getvalue()


class Actions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home)))
        self.game = self.home / 'Game & 日本語'
        self.target = self.game / 'Bin'
        self.plugins = self.target / 'OPTISCALER/Plugins'
        self.plugins.mkdir(parents=True)
        self.plugin = self.plugins / 'MFGUnlocker.asi'
        self.proxy = self.target / 'winmm.dll'
        self.proxy.write_bytes(b'owned proxy')
        self.ini = self.target / 'OptiScaler.ini'
        self.ini.write_bytes(b'\xef\xbb\xbf[Plugins]\r\nLoadAsiPlugins=auto\r\nPath=auto\r\n'
                             b'[FrameGen]\r\nFGOutput=XeFG\r\n[XeFG]\r\nInterpolationCount=5')
        self.key = digest(os.fsencode(self.game))
        state = self.home / '.dlor/state'
        self.core = state / 'dlor-optiscaler' / self.key / 'state.json'
        self.core.parent.mkdir(parents=True)
        self.journal = state / 'mfg-unlocker' / self.key / 'state.json'
        self.state = {'root': str(self.game), 'version': 1, 'target': 'Bin', 'proxy': 'winmm',
                      'components': [{'repository': 'optiscaler/OptiScaler-nightly', 'tag': 'nightly-20261231'}],
                      'files': {'Bin/winmm.dll': {'installed': digest(self.proxy.read_bytes())}}}
        self.core.write_text(json.dumps(self.state))
        self.install = runpy.run_path(str(SCRIPTS / 'install.py'))['action']
        self.uninstall = runpy.run_path(str(SCRIPTS / 'uninstall.py'))['action']
        self.runtime = self.install.__globals__
        self.url = self.enterContext(patch('urllib.request.urlopen', side_effect=AssertionError('unexpected network')))
        self.release(PLUGIN)

    def release(self, data):
        archive = package(data)
        self.runtime.update(DLL_SHA256=digest(data), DLL_SIZE=len(data),
                            ZIP_SHA256=digest(archive), ZIP_SIZE=len(archive))
        self.url.side_effect = lambda *a, **kw: io.BytesIO(archive)

    def apply(self):
        self.install([str(self.game)], None)

    def remove(self):
        self.uninstall([str(self.game)], None)

    def test_only_root_dll_repeat_and_offline_caches(self):
        original = self.ini.read_bytes()
        settings = self.plugins / 'RTXMFG-Universal.json'
        settings.write_bytes(b'user settings')
        self.apply()
        self.url.assert_called_once_with(self.runtime['URL'], timeout=60)
        self.assertEqual(self.plugin.read_bytes(), PLUGIN)
        self.assertEqual(set(self.plugins.iterdir()), {self.plugin, settings})
        self.assertEqual(list(self.game.rglob('*.dll')), [self.proxy])
        self.url.side_effect = AssertionError('must reuse cache')
        self.apply()
        self.remove()
        self.apply()
        self.remove()
        cache = self.home / '.dlor/cache/mfg-unlocker'
        next(cache.rglob('MFGUnlocker.dll')).write_bytes(b'corrupt')
        self.apply()
        self.assertEqual(self.plugin.read_bytes(), PLUGIN)
        self.remove()
        self.remove()
        self.assertEqual(set(self.plugins.iterdir()), {settings})
        self.assertEqual(settings.read_bytes(), b'user settings')
        self.assertEqual(self.ini.read_bytes(), original)
        self.assertEqual(json.loads(self.core.read_bytes()), self.state)

    def test_update_only_unchanged_owned_bytes(self):
        self.apply()
        self.release(b'new release')
        self.apply()
        self.assertEqual(self.plugin.read_bytes(), b'new release')
        self.plugin.write_bytes(b'user replacement')
        with self.assertRaisesRegex(ValueError, 'modified'):
            self.apply()
        self.remove()
        self.assertEqual(self.plugin.read_bytes(), b'user replacement')
        self.assertFalse(self.journal.exists())

    def test_update_interruption_allows_safe_uninstall(self):
        self.apply()
        self.release(b'updated')
        write = self.runtime['publish']

        def interrupt(path, data):
            if path == self.plugin:
                raise OSError('interrupted')
            write(path, data)

        with patch.dict(self.runtime, publish=interrupt), self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.plugin.read_bytes(), PLUGIN)
        self.remove()
        self.assertFalse(self.plugin.exists())

    def test_failed_first_journal_write_rolls_back_plugin(self):
        write = self.runtime['publish']

        def fail(path, data, **kwargs):
            if path == self.journal:
                raise OSError('disk full')
            write(path, data, **kwargs)

        with patch.dict(self.runtime, publish=fail), self.assertRaises(OSError):
            self.apply()
        self.assertFalse(self.plugin.exists())
        self.assertFalse(self.journal.exists())

    def test_custom_path_and_removal_after_core_or_path_change(self):
        folder = self.target / 'Mods #1' / 'Extras'
        folder.mkdir(parents=True)
        self.ini.write_bytes(b'[Libraries]\nOptiDllPath=Other\n[plugins]\nPath=.\\mods #1\\Extras\nLoadAsiPlugins=true')
        self.apply()
        chosen = folder / self.plugin.name
        self.assertEqual(chosen.read_bytes(), PLUGIN)
        self.ini.write_bytes(b'[Plugins]\nPath=auto\n')
        with self.assertRaisesRegex(ValueError, 'path changed'):
            self.apply()
        self.core.unlink()
        self.ini.unlink()
        self.remove()
        self.assertFalse(chosen.exists())
        self.assertFalse(self.plugin.exists())

    def test_custom_library_path(self):
        folder = self.target / 'Alt/plugins'
        folder.mkdir(parents=True)
        self.ini.write_bytes(b'[Libraries]\nOptiDllPath=alt\n')
        self.apply()
        self.assertEqual((folder / self.plugin.name).read_bytes(), PLUGIN)

    def borrowed_proxy(self):
        # A core Install over identical files can own only the changed INI.
        archive = digest(b'OptiScaler nightly archive')
        self.state['components'][0]['sha256'] = archive
        self.state['files'] = {'Bin/OptiScaler.ini': {'installed': digest(self.ini.read_bytes())}}
        self.core.write_text(json.dumps(self.state))
        receipt = self.home / '.dlor/cache/dlor-optiscaler/artifacts/packages' / (archive + '.json')
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'sha256': archive,
                                       'files': {'OptiScaler.dll': digest(self.proxy.read_bytes())}}))
        return receipt

    def test_identical_preexisting_proxy_can_host_plugin_without_becoming_owned(self):
        receipt = self.borrowed_proxy()
        originals = {p: p.read_bytes() for p in (self.proxy, self.core, self.ini, receipt)}
        self.apply()
        self.assertEqual(self.plugin.read_bytes(), PLUGIN)
        self.remove()
        self.assertFalse(self.plugin.exists())
        for path, data in originals.items():
            self.assertEqual(path.read_bytes(), data)

    def test_borrowed_proxy_requires_matching_active_journal_and_package(self):
        receipt = self.borrowed_proxy()
        package = json.loads(receipt.read_bytes())
        receipt.unlink()
        with self.assertRaisesRegex(ValueError, 'receipt'):
            self.apply()
        for bad in (dict(package, sha256='0' * 64), dict(package, files={}),
                    dict(package, files={'OptiScaler.dll': digest(b'other DLL')}),
                    dict(package, files={**package['files'], 'other/OptiScaler.dll': digest(b'other DLL')})):
            receipt.write_text(json.dumps(bad))
            with self.subTest(package=bad), self.assertRaises(ValueError):
                self.apply()
        receipt.write_text(json.dumps(package))
        # An empty journal indicates core uninstall. An explicit proxy record
        # takes precedence even when the file matches the package.
        for files in ({}, {'Bin/WINMM.dll': {'installed': digest(b'original')}},
                      {'Bin/winmm.dll': {'installed': digest(self.proxy.read_bytes()), 'pending': 'new'}}):
            self.core.write_text(json.dumps(dict(self.state, files=files)))
            with self.subTest(files=files), self.assertRaises(ValueError):
                self.apply()
        self.core.write_text(json.dumps(self.state))
        self.proxy.write_bytes(b'changed after core install')
        with self.assertRaisesRegex(ValueError, 'proxy'):
            self.apply()
        self.url.assert_not_called()
        self.assertFalse(self.plugin.exists())

    def test_unmanaged_incomplete_old_or_modified_core(self):
        self.core.unlink()
        with self.assertRaises(ValueError):
            self.apply()
        for change in ({'files': {}}, {'transaction': {}}, {'root': 'elsewhere'}, {'target': '../outside'},
                       {'components': [dict(self.state['components'][0], tag='nightly-20261025')]}):
            self.core.write_text(json.dumps(dict(self.state, **change)))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.apply()
        self.core.write_text(json.dumps(self.state))
        self.proxy.write_bytes(b'foreign')
        with self.assertRaisesRegex(ValueError, 'proxy'):
            self.apply()
        self.url.assert_not_called()

    def test_disabled_asi_and_unsafe_paths(self):
        for value in ('[Plugins]\nLoadAsiPlugins=false', '[Plugins]\nPath=../outside',
                      '[Plugins]\nPath="Mods"'):
            self.ini.write_text(value)
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.apply()
        self.url.assert_not_called()

    def test_existing_framegen_provider_is_left_alone(self):
        config = b'[Plugins]\nLoadAsiPlugins=true\n[FrameGen]\nFGNvngxReplacement=Custom Provider'
        self.ini.write_bytes(config)
        self.apply()
        self.assertEqual(self.plugin.read_bytes(), PLUGIN)
        self.assertEqual(self.ini.read_bytes(), config)
        self.remove()
        self.assertEqual(self.ini.read_bytes(), config)

    def test_foreign_named_and_renamed_copies_are_never_adopted(self):
        for candidate in (self.plugin, self.target / 'MFGUNLOCKER.DLL', self.target / 'version.dll',
                          self.plugins / 'other.asi', self.plugins / 'MFGUnlocker-loadlate.asi'):
            candidate.write_bytes(PLUGIN)
            with self.subTest(path=candidate), self.assertRaises(ValueError):
                self.apply()
            self.remove()
            self.assertEqual(candidate.read_bytes(), PLUGIN)
            candidate.unlink()
        self.url.assert_not_called()

    def test_bad_zip_or_member_never_published(self):
        self.url.side_effect = lambda *a, **kw: io.BytesIO(b'incomplete')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.apply()
        self.release(PLUGIN)
        self.runtime['DLL_SHA256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.apply()
        self.assertFalse(self.journal.exists())
        self.assertFalse(self.plugin.exists())
        self.assertFalse(list(self.home.rglob('*.zip')))

    def test_preflight_is_repeated_after_download(self):
        def replace(*args, **kwargs):
            self.plugin.write_bytes(b'concurrent user edit')
            return io.BytesIO(archive)
        archive = package(PLUGIN)
        self.runtime['ZIP_SHA256'] = digest(archive)
        self.url.side_effect = replace
        with self.assertRaisesRegex(ValueError, 'foreign'):
            self.apply()
        self.assertEqual(self.plugin.read_bytes(), b'concurrent user edit')
        self.assertFalse(self.journal.exists())

    def test_uninstall_refuses_hardlinks_and_unsafe_journals(self):
        self.apply()
        backup = self.plugins / 'backup'
        os.link(self.plugin, backup)
        with self.assertRaises(ValueError):
            self.remove()
        backup.unlink()
        self.journal.write_text(json.dumps(dict(json.loads(self.journal.read_bytes()), path='Bin/winmm.dll')))
        with self.assertRaises(ValueError):
            self.remove()
        self.assertEqual(self.proxy.read_bytes(), b'owned proxy')

    @unittest.skipUnless(os.name == 'posix', 'case-sensitive filesystem and symlinks')
    def test_ambiguous_or_redirected_plugin_folder(self):
        conflict = self.plugins.with_name('plugins')
        conflict.mkdir()
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            self.apply()
        conflict.rmdir()
        self.plugins.rmdir()
        self.plugins.symlink_to(self.home, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'Redirected'):
            self.apply()
        self.url.assert_not_called()

    def test_standalone_logging_and_offline_uninstall(self):
        self.apply()
        logs = self.home / '.dlor/logs/mfg-unlocker/uninstall'
        logs.mkdir(parents=True)
        for i in range(12):
            (logs / f'2000-{i:02}.log').touch()
        result = subprocess.run([sys.executable, '-IB', str(SCRIPTS / 'uninstall.py'), str(self.game)],
                                cwd=self.home, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.plugin.exists())
        retained = sorted(logs.glob('*.log'))
        self.assertEqual(len(retained), 10)
        self.assertIn('exit status 0', retained[-1].read_text(encoding='utf-8'))

    def test_unavailable_logging_does_not_block_removal(self):
        self.apply()
        (self.home / '.dlor/logs').write_bytes(b'preserve me')
        result = subprocess.run([sys.executable, '-IB', str(SCRIPTS / 'uninstall.py'), str(self.game)],
                                cwd=self.home, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('could not enable logging', result.stderr)
        self.assertFalse(self.plugin.exists())
