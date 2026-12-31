"""Check the commands as downloaded individually, outside a source checkout."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ROOT / 'recipes'


def commands():
    pattern = re.compile(r'~/.dlor/run ([\w-]+) ([\w-]+) ')
    return {match.groups() for recipe in json.loads((ROOT / 'recipes.json').read_bytes())
            for option in recipe['launchOptions'] for key in ('on', 'off')
            for match in pattern.finditer(option.get(key, ''))}


class ScriptTests(unittest.TestCase):
    def test_published_commands_are_reproducible_from_source(self):
        with tempfile.TemporaryDirectory() as temp:
            tree = Path(temp) / 'recipes'
            shutil.copytree(RECIPES, tree, ignore=shutil.ignore_patterns('tests', '__pycache__'))
            for recipe, script in commands():
                for suffix in ('.sh', '.py'):
                    (tree / recipe / 'scripts' / (script + suffix)).unlink()
            subprocess.run([sys.executable, '-I', '-B', str(tree / 'shared/build_scripts.py')],
                           check=True, stdout=subprocess.PIPE)
            for path in tree.glob('*/scripts/*'):
                if path.is_file():
                    relative = path.relative_to(tree)
                    self.assertTrue(path.read_bytes() == (RECIPES / relative).read_bytes(),
                                    f'Stale {relative}. Run pnpm scripts:build')
            for recipe, script in commands():
                self.assertTrue((tree / recipe / 'scripts' / (script + '.py')).exists())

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
                env = dict(os.environ, HOME=temp, PYTHONPATH=temp, PYTHONHOME=temp)
                for args in ([sys.executable, '-I', '-B', str(command)], ['bash', str(source.with_suffix('.sh'))]):
                    result = subprocess.run([*args, '--help'], cwd=home, env=env, text=True,
                                            capture_output=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('Usage:', result.stdout)
                logs = list((home / '.dlor/logs' / recipe / script).glob('*.log'))
                self.assertEqual(len(logs), 2)
                for log in logs:
                    self.assertIn('finished with exit status 0', log.read_text())
                self.assertFalse((home / '.dlor/cache').exists())


if __name__ == '__main__':
    unittest.main()
