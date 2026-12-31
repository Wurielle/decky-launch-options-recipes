"""Fetch an independently pinned manifest and loader for a multi-file action."""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile


def _source_cache(recipe, revision, modules):
    cache = Path.home().resolve(strict=True)
    for part in ('.dlor', 'cache', recipe, 'source', revision):
        cache /= part
        cache.mkdir(mode=0o700, exist_ok=True)
        info = cache.lstat()
        if cache.is_symlink() or (os.name == 'nt' and cache.is_junction()) or not cache.is_dir() or (
            os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o022)
        ):
            raise ValueError(f'unsafe cache directory: {cache}')
    if os.name == 'posix' and info.st_mode & 0o077:
        raise ValueError(f'source cache must be private and user owned: {cache}')
    for name in ('downloads.json', *modules):
        path = cache / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f'unsafe source cache file: {path}')
    return cache


def _child(command):
    # Forward diagnostics, never the game's stdin. Reap only our own subprocess.
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors='replace',
                               encoding='utf-8' if os.name == 'nt' else None)
    try:
        for line in process.stdout:
            print(line, end='', flush=True)
        return process.wait()
    except BaseException:
        # Give the loader a chance to reap any downloader it owns.
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        raise
    finally:
        process.stdout.close()


def _snapshot(cache, work, base, name, expected):
    if not isinstance(expected, str) or not re.fullmatch('[a-f0-9]{64}', expected):
        raise ValueError(f'invalid digest for {name}')
    cached = cache / name
    data = cached.read_bytes() if cached.is_file() else b''
    if not data or hashlib.sha256(data).hexdigest() != expected:
        print(f'Source cache checksum mismatch or missing; fetching {name}', flush=True)
        temporary = work / 'download'
        # Windows searches the current (possibly game) directory before PATH.
        curl = str(Path(os.environ['SystemRoot']) / 'System32/curl.exe') if os.name == 'nt' else 'curl'
        status = _child([curl, '-fL', '--silent', '--show-error', '--connect-timeout', '15',
                         '--max-time', '180', '--proto', '=https', '--proto-redir', '=https',
                         '--max-redirs', '5', '--tlsv1.2', '-o', str(temporary), base + name])
        if status:
            print(f'Error: {name} download failed (exit {status})', file=sys.stderr)
            raise SystemExit(status)
        data = temporary.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f'{name} checksum mismatch')
        temporary.replace(cached)
    # Copy authenticated bytes, never reopen the shared cache for execution.
    snapshot = work / name
    snapshot.write_bytes(data)
    snapshot.chmod(0o400)
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != expected:
        raise ValueError(f'{name} snapshot checksum mismatch')
    return snapshot


def run_bundle(args, operation, repository, revision, manifest_hash):
    if not (re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*', repository)
            and re.fullmatch('[a-f0-9]{40}', revision) and re.fullmatch('[a-f0-9]{64}', manifest_hash)):
        raise ValueError('invalid bundle repository, revision or digest')
    if args in (['-h'], ['--help']):
        print(f'Usage: {operation}.py GAME_DIRECTORY')
        return
    if not args or not args[0]:
        print('Error: missing game installation directory', file=sys.stderr)
        return 2

    def interrupt(number, frame):
        raise SystemExit(128 + number)

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    if hasattr(signal, 'SIGHUP'):
        signal.signal(signal.SIGHUP, interrupt)
    cache = _source_cache(BUNDLE_RECIPE, revision, MODULES)
    base = f'https://raw.githubusercontent.com/{repository}/{revision}/recipes/{BUNDLE_RECIPE}/scripts/'
    with tempfile.TemporaryDirectory(dir=cache, prefix='.loader.') as temporary:
        work = Path(temporary)
        manifest = _snapshot(cache, work, base, 'downloads.json', manifest_hash)
        runtime = json.loads(manifest.read_bytes())['runtime']
        if set(runtime) != set(MODULES):
            raise ValueError('unexpected runtime modules')
        loader = _snapshot(cache, work, base, 'loader.py', runtime['loader.py'])
        os.environ[MANIFEST_VARIABLE] = str(manifest)
        os.environ[MANIFEST_VARIABLE + '_SHA256'] = manifest_hash
        if os.name == 'nt':
            return _child([sys.executable, '-I', '-B', '-X', 'utf8', str(loader), operation, *args])
        return _child([sys.executable, '-I', '-B', str(loader), operation, *args])
