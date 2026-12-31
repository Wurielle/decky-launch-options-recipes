"""Check the commands as downloaded individually, outside a source checkout."""
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ROOT / 'recipes'


def commands():
    pattern = re.compile(r'~/.dlor/run ([\w-]+) ([\w-]+) ')
    return {match.groups() for recipe in json.loads((ROOT / 'recipes.json').read_bytes())
            for option in recipe['launchOptions'] for key in ('on', 'off')
            for match in pattern.finditer(option.get(key, ''))}


class ScriptTests(unittest.TestCase):
    def test_publication_requires_matching_runtime_and_manifest_at_each_pin(self):
        with tempfile.TemporaryDirectory() as temp:
            tree = Path(temp) / 'recipes'
            shutil.copytree(RECIPES, tree, ignore=shutil.ignore_patterns('tests', '__pycache__'))

            def git(*args):
                return subprocess.check_output(['git', '-c', 'core.autocrlf=false',
                                                '-c', 'user.name=Fixture', '-c', 'user.email=test@example.org',
                                                *args], cwd=temp, text=True).strip()

            def build(*args, failure=None):
                result = subprocess.run([sys.executable, '-IB', str(tree / 'shared/build_scripts.py'), *args],
                                        cwd=temp, capture_output=True, text=True)
                if failure is None:
                    self.assertEqual(result.returncode, 0, result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(failure, result.stderr)

            def snapshot():
                git('add', 'recipes')
                return git('commit-tree', git('write-tree'), '-m', 'fixture')

            git('init', '-q')
            original = snapshot()
            pins = sorted(tree.glob('*/actions/source.json'))
            self.assertTrue(pins)
            for pin in pins:
                data = json.loads(pin.read_bytes())
                data['revision'] = original
                pin.write_text(json.dumps(data))
            build('--verify-pins')
            for pin in pins:
                recipe = pin.parents[1]
                loader = recipe / 'scripts/loader.py'
                manifest = recipe / 'scripts/downloads.json'
                before = manifest.read_bytes()
                with self.subTest(recipe=recipe.name):
                    loader.write_bytes(loader.read_bytes() + b'# runtime edit\n')
                    build('--verify-pins', failure=f'{recipe.name}: downloads.json differs')
                    self.assertEqual(manifest.read_bytes(), before)
                    build()  # Explicit offline preparation still works before the repin.
                    self.assertNotEqual(manifest.read_bytes(), before)
                    build('--verify-pins', failure=f'{recipe.name}: downloads.json differs')
                    data = json.loads(pin.read_bytes())
                    data['revision'] = snapshot()
                    pin.write_text(json.dumps(data))
                    build('--verify-pins')
                    good = manifest.read_bytes()
                    manifest.write_bytes(json.dumps({**json.loads(good), 'fixture': True}).encode())
                    build('--verify-pins', failure=f'{recipe.name}: downloads.json differs')
                    manifest.write_bytes(good)
                    # A matching manifest cannot vouch for a different blob at the pin.
                    current = loader.read_bytes()
                    loader.write_bytes(b'# stale pinned loader\n')
                    wrong = snapshot()
                    loader.write_bytes(current)
                    pin.write_text(json.dumps({**data, 'revision': wrong}))
                    build('--verify-pins', failure=f'{recipe.name}: loader.py does not match')
                    pin.write_text(json.dumps(data))

    def test_windows_bundle_locks_retry_contention_only_with_a_deadline(self):
        # Both runtime bundles must work independently of the source checkout.
        for path in ('dlor-optiscaler/scripts/artifacts.py', 'anr-framegen/scripts/loader.py'):
            lock = runpy.run_path(str(RECIPES / path))['_windows_lock']
            crt = Mock()
            busy = PermissionError(errno.EACCES, 'locked')
            with self.subTest(path=path), patch.dict(sys.modules, msvcrt=crt), \
                    patch('time.sleep') as sleep, patch('time.monotonic') as clock:
                clock.side_effect = [0, 11, 600]
                crt.locking.side_effect = [busy, busy, None]
                lock(42)
                self.assertEqual(sleep.call_count, 2)
                crt.locking.assert_called_with(42, crt.LK_NBLCK, 1)

                clock.side_effect = [0, 3600]
                crt.locking.side_effect = busy
                with self.assertRaises(TimeoutError):
                    lock(42)
                clock.side_effect = [0]
                crt.locking.side_effect = OSError(errno.EBADF, 'bad descriptor')
                with self.assertRaisesRegex(OSError, 'bad descriptor'):
                    lock(42)
                self.assertEqual(sleep.call_count, 2)

    def test_published_commands_are_reproducible_from_source(self):
        with tempfile.TemporaryDirectory() as temp:
            tree = Path(temp) / 'recipes'
            shutil.copytree(RECIPES, tree, ignore=shutil.ignore_patterns('tests', '__pycache__'))
            for manifest in tree.glob('*/scripts/downloads.json'):
                for name in json.loads(manifest.read_bytes())['runtime']:
                    module = manifest.parent / name
                    module.write_bytes(module.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
            for recipe, script in commands():
                for suffix in ('.sh', '.py'):
                    (tree / recipe / 'scripts' / (script + suffix)).unlink()
            subprocess.run([sys.executable, '-I', '-B', str(tree / 'shared/build_scripts.py')],
                           check=True, stdout=subprocess.PIPE)
            for path in tree.glob('*/scripts/downloads.json'):
                self.assertEqual(path.read_bytes(), (RECIPES / path.relative_to(tree)).read_bytes())
            for recipe, script in commands():
                for suffix in ('.sh', '.py'):
                    relative = Path(recipe) / 'scripts' / (script + suffix)
                    self.assertTrue((tree / relative).read_bytes() == (RECIPES / relative).read_bytes(),
                                    f'Stale {relative}. Run pnpm scripts:build')

    def test_standalone_python_and_linux_commands(self):
        entries = commands()
        self.assertTrue(entries)
        self.assertEqual(entries, {(path.parents[1].name, path.stem)
                                   for path in RECIPES.glob('*/scripts/*.sh')})
        for recipe, script in sorted(entries):
            with self.subTest(recipe=recipe, script=script), tempfile.TemporaryDirectory() as temp:
                home = Path(temp)
                source = RECIPES / recipe / 'scripts' / script
                command = home / 'private copy.py'
                shutil.copyfile(source.with_suffix('.py'), command)
                env = dict(os.environ, HOME=temp, USERPROFILE=temp, PYTHONPATH=temp, PYTHONHOME=temp)
                wrapper = source.with_suffix('.sh')
                self.assertIn(command.read_bytes(), wrapper.read_bytes())
                variants = [[sys.executable, '-IB', str(command)]]
                if os.name == 'posix':
                    variants.append(['bash', str(wrapper)])
                for args in variants:
                    result = subprocess.run([*args, '--help'], cwd=home, env=env, text=True,
                                            capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('Usage:', result.stdout)
                logs = list((home / '.dlor/logs' / recipe / script).glob('*.log'))
                self.assertEqual(len(logs), len(variants))
                for log in logs:
                    self.assertIn('finished with exit status 0', log.read_text())
                self.assertFalse((home / '.dlor/cache').exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows embedded Python integration')
    def test_windows_single_directory_offline(self):
        cases = {
            ('anr-framegen', 'install'): (1, 'foreign addon directory'),
            ('anr-framegen', 'uninstall'): (0, 'no owned addon'),
            ('decky-launch-options', 'auto-update'): (0, 'Skipping DLO auto update on Windows'),
            ('dlor-optiscaler', 'install'): (1, 'No unique AMD64'),
            ('dlor-optiscaler', 'uninstall'): (0, 'uninstall completed'),
            ('non-steam', 'resize-window'): (0, 'Skipping window resize on Windows'),
            ('optiscaler', 'update-nightly'): (1, 'No fgmod OptiScaler installation'),
            ('reframework', 'uninstall'): (0, 'is not installed'),
            ('reframework', 'update'): (1, 'Expected an existing game directory'),
        }
        for (recipe, script), (status, message) in cases.items():
            with self.subTest(recipe=recipe, script=script), tempfile.TemporaryDirectory() as temp:
                home = Path(temp)
                game = home / 'Game 日本語 & spaces'
                # The updater queries live releases for valid paths. Exercise its refusal here.
                if (recipe, script) != ('reframework', 'update'):
                    game.mkdir()
                if recipe == 'anr-framegen':
                    (game / 'OptiScaler.ini').write_bytes(b'[FrameGen]\n')
                    (game / 'custom/Apex Neural Rendering/dlssg').mkdir(parents=True)
                bundle = 'dlor-optiscaler' if recipe == 'optiscaler' else recipe
                pin = RECIPES / bundle / 'actions/source.json'
                if pin.exists():
                    revision = json.loads(pin.read_bytes())['revision']
                    cache = home / '.dlor/cache' / bundle / 'source' / revision
                    cache.mkdir(parents=True)
                    sources = RECIPES / bundle / 'scripts'
                    manifest = (sources / 'downloads.json').read_bytes()
                    (cache / 'downloads.json').write_bytes(manifest)
                    for name, digest in json.loads(manifest)['runtime'].items():
                        data = (sources / name).read_bytes().replace(b'\r\n', b'\n')
                        self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
                        (cache / name).write_bytes(data)
                command = home / 'standalone action.py'
                shutil.copyfile(RECIPES / recipe / 'scripts' / (script + '.py'), command)
                logs = home / '.dlor/logs' / recipe / script
                logs.mkdir(parents=True)
                for index in range(12):
                    (logs / f'2000-{index:02}.log').touch()
                env = {'USERPROFILE': temp, 'SystemRoot': os.environ['SystemRoot'], 'TEMP': temp,
                       'TMP': temp, 'PATH': temp, 'HTTPS_PROXY': 'http://127.0.0.1:1'}
                result = subprocess.run([sys.executable, '-IB', str(command), str(game)], cwd=home,
                                        env=env, encoding='utf-8', capture_output=True, timeout=15)
                output = result.stdout + result.stderr
                self.assertEqual(result.returncode, status, output)
                self.assertIn(message, output)
                self.assertNotIn('fetching', output)
                self.assertFalse(list(home.rglob('.loader.*')))
                retained = sorted(logs.glob('*.log'))
                self.assertEqual(len(retained), 10)
                self.assertEqual(retained[0].name, '2000-03.log')
                self.assertIn(message, retained[-1].read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
