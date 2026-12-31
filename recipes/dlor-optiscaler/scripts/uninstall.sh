#!/usr/bin/env bash
# Generated Linux compatibility copy. The installed runner downloads only this file.
unset LD_PRELOAD PYTHONHOME PYTHONPATH
if [[ ${STEAM_RUNTIME:-} == /* ]]; then
    export LD_LIBRARY_PATH="${SYSTEM_LD_LIBRARY_PATH:-}"
    export PATH="${SYSTEM_PATH:-/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin}"
    unset STEAM_RUNTIME
fi
exec python3 -I -B - "$@" <<'DLOR_PYTHON'
#!/usr/bin/env python3
# Generated from recipes/dlor-optiscaler/actions and recipes/shared. Do not edit.
"""Common runtime for single-file recipe commands. No checkout or pip required."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import traceback


def _open_log(recipe, script):
    folder = Path.home().resolve(strict=True)
    for part in ('.dlor', 'logs', recipe, script):
        folder = folder / part
        folder.mkdir(mode=0o700, exist_ok=True)
        info = folder.lstat()
        if folder.is_symlink() or (os.name == 'nt' and folder.is_junction()) or not folder.is_dir() or (
            os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o022)
        ):
            raise OSError(f'unsafe log directory: {folder}')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%f')
    path = folder / f'{stamp}.{os.getpid()}.log'
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_APPEND, 0o600)
    return os.fdopen(fd, 'w', encoding='utf-8', errors='replace', buffering=1), path


def _prune_logs(folder):
    try:
        logs = sorted(p for p in folder.glob('*.log') if not p.is_symlink() and p.is_file())
        for path in logs[:-10]:
            try:
                path.unlink(missing_ok=True)
            except OSError as error:
                print(f'Warning: could not remove old logs: {error}', file=sys.stderr)
    except OSError as error:
        print(f'Warning: could not list old logs: {error}', file=sys.stderr)


class _ConsoleLog:
    def __init__(self, console, log):
        self.console, self.log = console, log

    def write(self, text):
        try:
            if self.console is not None:
                self.console.write(text)
        except (OSError, UnicodeError):
            pass
        if self.log is not None:
            try:
                self.log.write(text)
            except OSError as error:
                self.log = None
                self.write(f'Warning: log write failed: {error}\n')
        return len(text)

    def flush(self):
        for stream in (self.console, self.log):
            if stream is not None:
                try:
                    stream.flush()
                except OSError:
                    pass


def _run(recipe, script, action):
    # DLO captures pipes. Avoid losing a whole diagnostic to the Windows code page.
    if os.name == 'nt':
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(encoding='utf-8', errors='replace')
    log = path = None
    try:
        log, path = _open_log(recipe, script)
    except (OSError, RuntimeError) as error:
        print(f'Warning: could not enable logging: {error}', file=sys.stderr)
    status = 1
    try:
        with redirect_stdout(_ConsoleLog(sys.stdout, log)), redirect_stderr(_ConsoleLog(sys.stderr, log)):
            print(f'Starting {recipe}/{script}', flush=True)
            if path:
                _prune_logs(path.parent)
            try:
                status = action(sys.argv[1:], path) or 0
            except KeyboardInterrupt:
                status = 130
            except SystemExit as error:
                status = error.code if isinstance(error.code, int) else 1
            except Exception:
                print(f'Error: {recipe}/{script} failed', file=sys.stderr)
                traceback.print_exc()
            print(f'{recipe}/{script} finished with exit status {status}.', flush=True)
    finally:
        if log is not None:
            try:
                log.close()
            except OSError as error:
                print(f'Warning: could not close log: {error}', file=sys.stderr)
    return status


BUNDLE_RECIPE = 'dlor-optiscaler'
BUNDLE_REPOSITORY = 'Wurielle/decky-launch-options-recipes'
BUNDLE_REVISION = '9ed29efb9cf7a98fdc474f1495bdf5ca61a3a6e8'
MANIFEST_SHA256 = '2f3f6a1ebb4eb909dd234823d0f54cac6ac5ae3ce3e4b8588297aee1818fdadc'
MODULES = ('loader.py', 'installer.py', 'artifacts.py', 'game_discovery.py', 'update_optiscaler_config.py', 'nightly.py')
OPERATION = 'uninstall'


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


MANIFEST_VARIABLE = 'DLOR_OPTISCALER_MANIFEST'


def action(args, log_path):
    if OPERATION == 'upgrade':
        if args in (['--help'], ['-h']):
            print('Usage: update-nightly.py GAME_DIRECTORY')
            return
        if len(args) != 1 or not args[0] or not Path(args[0]).is_dir():
            raise ValueError(f'missing or invalid game directory: {args!r}')
    # Only the physical command selects the action. These assignments affect
    # the isolated helper and never leak back into the game.
    os.environ.pop('DLOR_OPTISCALER_ACTION', None)
    os.environ.pop('DLOR_OPTISCALER_LATEST', None)
    if OPERATION == 'install':
        os.environ['SteamDeck'] = '0'
    revision = os.environ.setdefault('DLOR_OPTISCALER_SOURCE_REVISION', BUNDLE_REVISION)
    repository = os.environ.setdefault('DLOR_OPTISCALER_SOURCE_REPOSITORY', BUNDLE_REPOSITORY)
    return run_bundle(args, OPERATION, repository, revision, MANIFEST_SHA256)


if __name__ == '__main__':
    sys.exit(_run('dlor-optiscaler', 'uninstall', action))
DLOR_PYTHON
