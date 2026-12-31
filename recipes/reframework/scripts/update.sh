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
# Generated from recipes/reframework/actions and recipes/shared. Do not edit.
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


from pathlib import Path

DLL_NAME = 'dinput8.dll'


def target_directory(value):
    if value:
        target = Path(value)
        if target.is_dir():
            return target.resolve(strict=True)
        if target.is_file() and target.suffix.lower() == '.exe':
            return target.parent.resolve(strict=True)
    raise ValueError(f'Expected an existing game directory or .exe: {value!r}')


def run_operation(args, operation):
    if len(args) != 1 or args[0] in ('-h', '--help'):
        print(f'Usage: {operation.__name__}.py GAME_DIRECTORY_OR_EXE')
        return 0 if args and args[0] in ('-h', '--help') else 2
    operation(target_directory(args[0]) / DLL_NAME)


import os
import re
import shutil
import signal
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

RELEASES = 'https://github.com/praydog/REFramework-nightly/releases'
ARCHIVE = 'REFramework.zip'


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != 'https':
            raise ValueError('Refusing non-HTTPS release redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, output=None):
    opener = urllib.request.build_opener(SecureRedirect())
    for attempt in range(4):
        try:
            with opener.open(url, timeout=30) as response:
                if output is not None:
                    with output.open('wb') as stream:
                        shutil.copyfileobj(response, stream)
                return response.geturl()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
            time.sleep(1)


def latest_version():
    url = urllib.parse.urlsplit(request(f'{RELEASES}/latest'))
    tag = url.path.rstrip('/').rsplit('/', 1)[-1]
    if tag == 'latest' or not re.fullmatch(r'[a-zA-Z0-9_-][a-zA-Z0-9_.-]*', tag):
        raise ValueError(f'Invalid latest release version: {tag!r}')
    return tag


def extract(archive, target):
    with zipfile.ZipFile(archive) as package:
        dll, = [entry for entry in package.infolist() if entry.filename == DLL_NAME]
        if not 0 < dll.file_size <= 256 * 1024 * 1024:
            raise ValueError('Invalid DLL size')
        with package.open(dll) as source, target.open('wb') as output:
            shutil.copyfileobj(source, output)


def prepare(directory, version):
    archive = directory / ARCHIVE
    cached = directory / DLL_NAME
    if cached.is_symlink() or archive.is_symlink():
        raise ValueError('Refusing symlinked cache files')
    if cached.is_file() and cached.stat().st_size:
        print(f'Using cached {cached}.')
        return cached
    with tempfile.TemporaryDirectory(dir=directory) as work:
        candidate = Path(work) / DLL_NAME
        if archive.is_file():
            try:
                extract(archive, candidate)
            except (zipfile.BadZipFile, ValueError, RuntimeError, EOFError, zlib.error) as error:
                print(f'Invalid cached archive, downloading again: {error}')
            else:
                candidate.replace(cached)
                return cached
        download = Path(work) / ARCHIVE
        request(f'{RELEASES}/download/{version}/{ARCHIVE}', download)
        extract(download, candidate)
        download.replace(archive)
        candidate.replace(cached)
    return cached


def update(destination):
    root = os.environ.get('REFRAMEWORK_CACHE_DIR') or Path(tempfile.gettempdir()) / 'update-reframework'
    version = latest_version()
    directory = Path(root) / version
    for folder in (directory.parent, directory):
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        if folder.is_symlink() or (os.name == 'nt' and folder.is_junction()) or (
                os.name == 'posix' and folder.stat().st_uid != os.getuid()):
            raise ValueError(f'Unsafe cache directory: {folder}')
    cached = prepare(directory, version)
    # Stage beside the destination so a failed copy cannot truncate the game DLL.
    with tempfile.TemporaryDirectory(dir=destination.parent) as work:
        staged = Path(work) / DLL_NAME
        shutil.copyfile(cached, staged)
        staged.replace(destination)
    print(f'Installed: {destination}\nVersion: {version}\nCache: {directory}')


def action(args, log_path):
    def interrupt(number, frame):
        raise SystemExit(128 + number)

    # Unwind both staging directories and let the shared entrypoint log the exit.
    signals = [signal.SIGTERM]
    if hasattr(signal, 'SIGHUP'):
        signals.append(signal.SIGHUP)
    previous = {number: signal.signal(number, interrupt) for number in signals}
    try:
        return run_operation(args, update)
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


if __name__ == '__main__':
    sys.exit(_run('reframework', 'update', action))
DLOR_PYTHON
