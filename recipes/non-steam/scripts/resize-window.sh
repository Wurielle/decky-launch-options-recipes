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
# Generated from recipes/non-steam/actions and recipes/shared. Do not edit.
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


import ctypes
import ctypes.util
import hashlib
import io
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request


# Debian's small, older-glibc builds run on SteamOS and other Linux hosts without
# installing a system package. Pin both package and binary; never extract paths
# from the archive wholesale. Keep copyright alongside the downloaded binary.
WMCTRL_VERSION = '1.07-7+b1'
WMCTRL_PACKAGES = {
    'x86_64': ('amd64', '72188c2d0bca19ecfa98382685163c8176a0390a229f8584672b32229114c54f',
               '568efc486349f64ddf2e2bbced9a2d79090c009edf602a0d6cdc78a7bf93f028'),
    'aarch64': ('arm64', '281b4ac63f623d62039d7001ddefe0e8681284918d7d665e0fe5b8aa0d90c047',
                '78fc2cc154518a9b615b14baee7b9ed525c74891b5046899f38b1937c220ad43'),
}


def valid_file(path, digest):
    return (path.is_file() and not path.is_symlink()
            and hashlib.sha256(path.read_bytes()).hexdigest() == digest)


def wmctrl_payload(package):
    if package[:8] != b'!<arch>\n':
        raise ValueError('Invalid wmctrl Debian archive.')
    offset = 8
    while offset + 60 <= len(package):
        header = package[offset:offset + 60]
        size = int(header[48:58])
        start = offset + 60
        if header[58:60] != b'`\n' or size < 0 or start + size > len(package):
            raise ValueError('Invalid wmctrl archive member.')
        name = header[:16].decode('ascii').strip().rstrip('/')
        if name == 'data.tar.xz':
            with tarfile.open(fileobj=io.BytesIO(package[start:start + size]), mode='r:xz') as archive:
                result = []
                for name in ['./usr/bin/wmctrl', './usr/share/doc/wmctrl/copyright']:
                    member = archive.getmember(name)
                    if not member.isfile() or member.size > 1024 * 1024:
                        raise ValueError('Invalid wmctrl payload file.')
                    result.append(archive.extractfile(member).read())
                return result
        offset = start + size + size % 2
    raise ValueError('wmctrl archive has no supported data payload.')


def ensure_wmctrl():
    installed = shutil.which('wmctrl')
    if installed:
        return installed
    machine = platform.machine()
    if machine not in WMCTRL_PACKAGES:
        raise RuntimeError(f'Install wmctrl manually on unsupported architecture {machine}.')
    arch, package_hash, binary_hash = WMCTRL_PACKAGES[machine]
    asset = f'wmctrl_{WMCTRL_VERSION}_{arch}.deb'
    root = Path(os.environ.get('DLOR_NON_STEAM_CACHE_DIR', Path.home() / '.dlor/cache/non-steam'))
    cache = root / 'wmctrl' / WMCTRL_VERSION / arch
    cache.mkdir(parents=True, exist_ok=True)
    binary, package = cache / 'wmctrl', cache / asset
    # Concurrent launches share one download/extraction; atomic replacements keep
    # an interrupted installation from becoming a usable cache entry.
    import fcntl
    with (cache / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if valid_file(binary, binary_hash) and (cache / 'copyright').is_file():
            binary.chmod(0o755)
            print(f'Using cached wmctrl: {binary}', flush=True)
            return str(binary)
        with tempfile.TemporaryDirectory(prefix='.install-', dir=cache) as staging:
            staging = Path(staging)
            if not valid_file(package, package_hash):
                print(f'Downloading {asset} from deb.debian.org.', flush=True)
                url = f'https://deb.debian.org/debian/pool/main/w/wmctrl/{asset}'
                with urllib.request.urlopen(url, timeout=15) as response:
                    content = response.read(1024 * 1024 + 1)
                if len(content) > 1024 * 1024 or hashlib.sha256(content).hexdigest() != package_hash:
                    raise ValueError('wmctrl package SHA-256 verification failed.')
                download = staging / asset
                download.write_bytes(content)
                download.replace(package)
            executable, copyright = wmctrl_payload(package.read_bytes())
            if hashlib.sha256(executable).hexdigest() != binary_hash:
                raise ValueError('wmctrl binary SHA-256 verification failed.')
            for name, content, mode in [('copyright', copyright, 0o644), ('wmctrl', executable, 0o755)]:
                target = staging / name
                target.write_bytes(content)
                target.chmod(mode)
                target.replace(cache / name)
        print(f'Cached wmctrl: {binary}', flush=True)
        return str(binary)


def dimensions(value, screen):
    if value == 'fullscreen':
        return screen
    match = re.fullmatch(r'([1-9][0-9]{2,4})x([1-9][0-9]{2,4})', value)
    if not match:
        raise ValueError('Choose fullscreen or WIDTHxHEIGHT for DLOR_NON_STEAM_APP_SIZE.')
    width, height = map(int, match.groups())
    if width > 16384 or height > 16384:
        raise ValueError('App dimensions must not exceed 16384 pixels.')
    return width, height


def parent_pid(pid):
    for line in (Path('/proc') / str(pid) / 'status').read_text().splitlines():
        if line.startswith('PPid:'):
            return int(line.split()[1])
    return 0


def belongs_to_app(pid, appid):
    # XRes supplies the host PID even when Flatpak's _NET_WM_PID uses a sandbox
    # PID. Walk parents for applications which remove Steam's environment.
    seen = set()
    while pid > 1 and pid not in seen and len(seen) < 64:
        seen.add(pid)
        try:
            values = dict(part.split(b'=', 1) for part in
                          (Path('/proc') / str(pid) / 'environ').read_bytes().split(b'\0') if b'=' in part)
            value = values.get(b'SteamAppId', values.get(b'SteamAppID'))
            if value is not None:
                return value == appid.encode()
            pid = parent_pid(pid)
        except (OSError, ValueError):
            return False
    return False


class ClientSpec(ctypes.Structure):
    _fields_ = [('client', ctypes.c_ulong), ('mask', ctypes.c_ulong)]


class ClientValue(ctypes.Structure):
    _fields_ = [('spec', ClientSpec), ('length', ctypes.c_long), ('value', ctypes.c_void_p)]


class X11:
    def __init__(self):
        self.xlib = ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
        self.xres = ctypes.CDLL(ctypes.util.find_library('XRes') or 'libXRes.so.1')
        self.xlib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.xlib.XOpenDisplay.restype = ctypes.c_void_p
        self.xlib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.xlib.XDefaultScreen.argtypes = [ctypes.c_void_p]
        self.xlib.XDisplayWidth.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.xlib.XDisplayHeight.argtypes = [ctypes.c_void_p, ctypes.c_int]
        # A window may disappear between enumeration and XRes lookup.
        handler = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
        self.error_handler = handler(lambda _display, _event: 0)
        self.xlib.XSetErrorHandler.argtypes = [handler]
        self.xlib.XSetErrorHandler(self.error_handler)
        self.xres.XResQueryClientIds.argtypes = [ctypes.c_void_p, ctypes.c_long,
                                               ctypes.POINTER(ClientSpec), ctypes.POINTER(ctypes.c_long),
                                               ctypes.POINTER(ctypes.POINTER(ClientValue))]
        self.xres.XResGetClientPid.argtypes = [ctypes.POINTER(ClientValue)]
        self.xres.XResGetClientPid.restype = ctypes.c_int
        self.xres.XResClientIdsDestroy.argtypes = [ctypes.c_long, ctypes.POINTER(ClientValue)]
        self.display = self.xlib.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError('Cannot connect to the app X11 display.')

    def screen_size(self):
        screen = self.xlib.XDefaultScreen(self.display)
        return (self.xlib.XDisplayWidth(self.display, screen),
                self.xlib.XDisplayHeight(self.display, screen))

    def window_pid(self, window):
        spec = ClientSpec(int(window, 16), 2)  # XRES_CLIENT_ID_PID_MASK
        count = ctypes.c_long()
        values = ctypes.POINTER(ClientValue)()
        self.xres.XResQueryClientIds(self.display, 1, ctypes.byref(spec), ctypes.byref(count), ctypes.byref(values))
        try:
            for index in range(count.value):
                pid = self.xres.XResGetClientPid(ctypes.byref(values[index]))
                if pid > 0:
                    return pid
            return 0
        finally:
            self.xres.XResClientIdsDestroy(count, values)

    def close(self):
        self.xlib.XCloseDisplay(self.display)


def windows():
    result = subprocess.run(['xwininfo', '-root', '-children'], capture_output=True, text=True, timeout=3, check=True)
    for line in result.stdout.splitlines():
        match = re.match(r'\s*(0x[0-9a-fA-F]+)\s+.*\s([0-9]+)x([0-9]+)[+-]', line)
        if match and int(match[2]) >= 200 and int(match[3]) >= 100:
            yield match[1]


def main_window(window):
    result = subprocess.run(['xprop', '-id', window, '_NET_WM_WINDOW_TYPE', 'WM_TRANSIENT_FOR'],
                            capture_output=True, text=True, timeout=3, check=True)
    # Do not resize menus, tooltips, splash screens, or child dialogs.
    excluded = ('_DIALOG', '_MENU', '_TOOLTIP', '_SPLASH', '_POPUP', '_DROPDOWN', '_NOTIFICATION')
    return not any(kind in result.stdout for kind in excluded) and 'window id #' not in result.stdout


def monitor(x11, appid, size, deadline, wmctrl='wmctrl'):
    while time.monotonic() < deadline:
        for window in windows():
            if not belongs_to_app(x11.window_pid(window), appid) or not main_window(window):
                continue
            width, height = dimensions(size, x11.screen_size())
            # Flatpak launchers can reparent the app outside Steam's reaper.
            # Tag only the verified app window so Gaming Mode can focus it.
            subprocess.run(['xprop', '-id', window, '-f', 'STEAM_GAME', '32c',
                            '-set', 'STEAM_GAME', appid], check=True, timeout=3)
            # Retry during startup because a restored session can resize its main
            # window after it appears. Stop afterward so manual resizing works.
            subprocess.run([wmctrl, '-ir', window, '-b', 'remove,fullscreen,maximized_vert'], check=True, timeout=3)
            subprocess.run([wmctrl, '-ir', window, '-b', 'remove,maximized_horz'], check=True, timeout=3)
            for _ in range(6):
                subprocess.run([wmctrl, '-ir', window, '-e', f'0,0,0,{width},{height}'], check=True, timeout=3)
                time.sleep(.5)
            print(f'Resized app {appid} window {window} to {width}x{height}.', flush=True)
            return
        time.sleep(.25)
    raise RuntimeError('No matching app window appeared within 30 seconds; leaving other windows unchanged.')


def action(args, log_path):
    if args and args[0] in ('-h', '--help'):
        print('Usage: DLOR_NON_STEAM_APP_SIZE=fullscreen|WIDTHxHEIGHT resize-window.py [GAME_DIRECTORY]')
        return
    if os.name == 'nt':
        print('Skipping window resize on Windows. This action requires Linux and X11/XWayland.')
        return
    for tool in ('xwininfo', 'xprop'):
        if not shutil.which(tool):
            raise RuntimeError(f'required host command not found: {tool}')
    size = os.environ.get('DLOR_NON_STEAM_APP_SIZE', '')
    dimensions(size, (1, 1))  # Validate before detaching.
    appid = os.environ.get('SteamAppId', os.environ.get('SteamAppID', ''))
    if not appid.isascii() or not appid.isdecimal() or not 0 < int(appid) < 2 ** 32:
        raise ValueError('A valid SteamAppId is required to identify this app safely.')
    if not os.environ.get('DISPLAY'):
        raise ValueError('App Size requires an X11/XWayland display.')
    # Check libraries/display before reporting successful monitor startup.
    connection = X11()
    connection.close()
    pid = os.fork()
    if pid:
        print(f'Waiting for app {appid} in background (monitor {pid}).', flush=True)
        return
    os.setsid()
    status = 0
    try:
        # Avoid keeping the runner's tee/output pipes alive. Logging is best effort.
        try:
            output = os.open(log_path or os.devnull, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        except OSError:
            output = os.open(os.devnull, os.O_WRONLY)
        source = os.open(os.devnull, os.O_RDONLY)
        os.dup2(source, 0)
        os.dup2(output, 1)
        os.dup2(output, 2)
        os.close(source)
        os.close(output)
        # The launcher must see EOF immediately. The detached monitor writes
        # directly to the same log, without teeing messages a second time.
        sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
        wmctrl = ensure_wmctrl()
        x11 = X11()
        try:
            monitor(x11, appid, size, time.monotonic() + 30, wmctrl)
        finally:
            x11.close()
    except Exception as error:
        print(f'Error: resize-window monitor: {error}', file=sys.stderr, flush=True)
        status = 1
    finally:
        print(f'resize-window monitor finished with exit status {status}.', flush=True)
        os._exit(status)


if __name__ == '__main__':
    sys.exit(_run('non-steam', 'resize-window', action))
DLOR_PYTHON
