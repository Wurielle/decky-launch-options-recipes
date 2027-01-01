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
# Generated from recipes/mfg-unlocker/actions and recipes/shared. Do not edit.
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


from contextlib import contextmanager
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import tempfile

PLUGIN = 'MFGUnlocker.asi'


def checked(base, relative):
    """Match Windows spelling without traversing links or ambiguous components."""
    path = PurePosixPath(relative)
    if path.is_absolute() or '\\' in relative or ':' in relative or '\0' in relative:
        raise ValueError('Unsafe relative path')
    for part in path.parts:
        reserved = ntpath.isreserved(part) if hasattr(ntpath, 'isreserved') else PureWindowsPath(part).is_reserved()
        if (part.endswith((' ', '.')) or reserved
                or any(c in part for c in '<>"|?*')):
            raise ValueError('Unsafe Windows path component')
        matches = [p for p in base.iterdir() if p.name.casefold() == part.casefold()] if base.exists() else []
        if len(matches) > 1:
            raise ValueError(f'Ambiguous path under {base}')
        base = matches[0] if matches else base / part
        if base.is_symlink() or (os.name == 'nt' and base.is_junction()):
            raise ValueError(f'Redirected path: {base}')
    return base


def private_dir(home, relative):
    for part in relative.split('/'):
        home = checked(home, part)
        home.mkdir(mode=0o700, exist_ok=True)
        info = home.stat()
        if os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o022):
            raise ValueError(f'Unsafe state or cache directory: {home}')
    return home


def regular(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f'Expected a single regular file: {path}')
    return True


def checksum(path):
    if regular(path):
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        return digest.hexdigest()


@contextmanager
def locked(directory):
    path = checked(directory, 'lock')
    regular(path)
    with path.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def publish(path, data, *, create=False):
    fd, name = tempfile.mkstemp(dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if not create:
            temp.replace(path)
        elif os.name == 'nt':
            temp.rename(path)  # Windows rename refuses existing destinations.
        else:
            os.link(temp, path)  # Atomic no-clobber on Linux.
    finally:
        temp.unlink(missing_ok=True)


def owned(root, journal):
    if not regular(journal):
        return None, set()
    record = json.loads(journal.read_bytes())
    # During an interrupted update either previous or new bytes can be on disk.
    hashes = {record['installed']}
    if 'previous' in record:
        hashes.add(record['previous'])
    relative = record['path']
    if (record.get('root') != str(root) or record.get('version') != 1
            or PurePosixPath(relative).name.casefold() != PLUGIN.casefold()
            or not all(re.fullmatch('[a-f0-9]{64}', value) for value in hashes)):
        raise ValueError('Invalid MFG Unlocker ownership record')
    return checked(root, relative), hashes


def run(args, operation):
    if args in (['-h'], ['--help']):
        print(f'Usage: {operation.__name__}.py GAME_DIRECTORY')
        return
    if not args or not args[0] or not Path(args[0]).is_dir():
        raise ValueError('Expected a game installation directory')
    root = Path(args[0]).resolve(strict=True)
    home = Path.home().resolve(strict=True)
    key = hashlib.sha256(os.fsencode(root)).hexdigest()
    directory = private_dir(home, f'.dlor/state/mfg-unlocker/{key}')
    with locked(directory):
        journal = checked(directory, 'state.json')
        path, hashes = owned(root, journal)
        operation(home, root, key, journal, path, hashes)


def uninstall(home, root, key, journal, path, hashes):
    # No core, configuration or download needed, even after a plugin path change.
    if path is None:
        print('No owned MFG Unlocker plugin')
        return
    current = checksum(path)
    if current is not None:
        if current not in hashes:
            print(f'Preserving modified plugin: {path}')
        else:
            path.unlink()
            print(f'Uninstalled: {path}')
    journal.unlink()


def action(args, log_path):
    return run(args, uninstall)


if __name__ == '__main__':
    sys.exit(_run('mfg-unlocker', 'uninstall', action))
DLOR_PYTHON
