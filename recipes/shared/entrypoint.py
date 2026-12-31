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
