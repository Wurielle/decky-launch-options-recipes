"""Assemble standalone Python actions and single-download Linux compatibility files."""
import argparse
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

SHARED = Path(__file__).resolve().parent
SHELL = '''#!/usr/bin/env bash
# Generated Linux compatibility copy. The installed runner downloads only this file.
unset LD_PRELOAD PYTHONHOME PYTHONPATH
if [[ ${STEAM_RUNTIME:-} == /* ]]; then
    export LD_LIBRARY_PATH="${SYSTEM_LD_LIBRARY_PATH:-}"
    export PATH="${SYSTEM_PATH:-/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin}"
    unset STEAM_RUNTIME
fi
exec python3 -I -B - "$@" <<'DLOR_PYTHON'
'''


def source(path):
    return path.read_text(encoding='utf-8').rstrip() + '\n\n\n'


def emit(directory, recipe, script, body, source_recipe):
    command = (f'#!/usr/bin/env python3\n# Generated from recipes/{source_recipe}/actions and recipes/shared. Do not edit.\n'
               + source(SHARED / 'entrypoint.py') + body
               + f"if __name__ == '__main__':\n    sys.exit(_run({recipe!r}, {script!r}, action))\n")
    compile(command, script + '.py', 'exec')
    if 'DLOR_PYTHON' in command.splitlines():
        raise ValueError('reserved Linux adapter delimiter')
    directory.mkdir(exist_ok=True)
    (directory / (script + '.py')).write_bytes(command.encode())
    (directory / (script + '.sh')).write_bytes((SHELL + command + 'DLOR_PYTHON\n').encode())


def build_actions(root):
    for path in sorted(root.glob('*/actions/*.py')):
        if path.stem in ('common', 'bundle'):
            continue
        common = path.with_name('common.py')
        body = (source(common) if common.exists() else '') + source(path)
        recipe = path.parent.parent
        emit(recipe / 'scripts', recipe.name, path.stem, body, recipe.name)


def verify_bundle(directory, recipe, revision, raw, runtime):
    # Compare against published Git bytes, including manifest-only asset changes.
    # Checking the working tree alone misses a runtime commit pushed before repinning.
    def blob(name):
        target = f'{revision}:recipes/{recipe}/scripts/{name}'
        result = subprocess.run(['git', 'cat-file', 'blob', target], cwd=directory,
                                stdout=subprocess.PIPE)
        if result.returncode:
            raise ValueError(f'Cannot verify {target}. Fetch the pinned history before publishing.')
        return result.stdout

    if blob('downloads.json') != raw:
        raise ValueError(f'{recipe}: downloads.json differs from {revision}. '
                         'Commit the bundle, repin actions/source.json and regenerate the entrypoints.')
    for name, digest in runtime.items():
        if hashlib.sha256(blob(name)).hexdigest() != digest:
            raise ValueError(f'{recipe}: {name} does not match the manifest at {revision}')


def build_bundle(directory, recipe, modules, entries, flag):
    pin = directory.parent / 'actions/source.json'
    defaults = json.loads(pin.read_bytes())
    parser = argparse.ArgumentParser(description='Regenerate pinned Python recipe commands')
    parser.add_argument('--verify-pins', action='store_true',
                        help='Require the generated manifest and runtime to match the pinned Git commit')
    for key in ('revision', 'repository'):
        parser.add_argument(f'--{flag}-{key}', dest=key, default=defaults[key])
    args = parser.parse_args()
    revision, repository = args.revision, args.repository
    if not re.fullmatch('[a-f0-9]{40}', revision):
        raise ValueError('expected a full lowercase Git commit')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*', repository):
        raise ValueError('expected owner/repository')
    path = directory / 'downloads.json'
    manifest = json.loads(path.read_bytes()) if path.exists() else {'version': 1, 'downloads': {}}
    # Hash the LF bytes Git publishes even in a checkout predating .gitattributes.
    runtime = {name: hashlib.sha256((directory / name).read_bytes().replace(b'\r\n', b'\n')).hexdigest()
               for name in modules}
    manifest['runtime'] = runtime
    raw = (json.dumps(manifest, indent=2) + '\n').encode()
    if args.verify_pins:
        verify_bundle(directory, recipe, revision, raw, runtime)
    pin.write_bytes((json.dumps({'repository': repository, 'revision': revision}, indent=2) + '\n').encode())
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    for destination, owner, script, operation in entries:
        body = (f'BUNDLE_RECIPE = {recipe!r}\nBUNDLE_REPOSITORY = {repository!r}\n'
                f'BUNDLE_REVISION = {revision!r}\nMANIFEST_SHA256 = {digest!r}\n'
                f'MODULES = {modules!r}\nOPERATION = {operation!r}\n\n\n'
                + source(SHARED / 'bundle.py') + source(directory.parent / 'actions/bundle.py'))
        emit(destination, owner, script, body, recipe)
    print(json.dumps({'runtime': runtime, 'MANIFEST_SHA256': digest}, indent=2))


if __name__ == '__main__':
    build_actions(SHARED.parent)
    for config in sorted(SHARED.parent.glob('*/actions/bundle.py')):
        generator = config.parent.parent / 'scripts/update-source-hashes.py'
        subprocess.run([sys.executable, '-I', '-B', str(generator), *sys.argv[1:]], check=True)
