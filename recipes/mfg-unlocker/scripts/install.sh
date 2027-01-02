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


import configparser
import io
import urllib.request
import zipfile

VERSION = 'v1.8.2'
ASSET = f'MFGUnlocker-{VERSION}.zip'
URL = f'https://github.com/dashdogy/MFG-Unlocker/releases/download/{VERSION}/{ASSET}'
# Both digests are published in the release's SHA256SUMS.txt.
ZIP_SHA256 = 'b8cd74e4aed75478e0a93e81e66c26fcb3e4ee22ea4533e3d95df4b2f16c1a35'
DLL_SHA256 = 'b61d7f8441a369b2b2c795b73ed4a17d2ca379ed26ab48f45bd31c50a442089a'
ZIP_SIZE = 7198261
DLL_SIZE = 20100096
MEMBER = 'MFGUnlocker.dll'
PROXIES = ('dxgi', 'winmm', 'version', 'd3d12', 'dbghelp', 'wininet', 'winhttp')


def verified(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('MFG Unlocker checksum mismatch')
    return data


def payload(home):
    cache = private_dir(home, f'.dlor/cache/mfg-unlocker/{VERSION}/{ASSET}.contents')
    dll = checked(cache, MEMBER)
    if checksum(dll) == DLL_SHA256:
        return verified(dll.read_bytes(), DLL_SHA256)
    archive = checked(cache.parent, ASSET)
    download = checksum(archive) != ZIP_SHA256
    if download:
        print(f'Downloading {URL}')
        with urllib.request.urlopen(URL, timeout=60) as response:
            data = response.read(ZIP_SIZE + 1)
    else:
        data = archive.read_bytes()
    # Read a single root member in memory. Never unpack the extra SDK folder.
    with zipfile.ZipFile(io.BytesIO(verified(data, ZIP_SHA256))) as package:
        members = [m for m in package.infolist() if m.filename.casefold() == MEMBER.casefold()]
        if len(members) != 1 or members[0].filename != MEMBER or members[0].file_size != DLL_SIZE:
            raise ValueError('Unexpected MFG Unlocker archive layout')
        plugin = verified(package.read(members[0]), DLL_SHA256)
    if download:
        publish(archive, data)
    publish(dll, plugin)
    return plugin


def configured(root, target, value):
    value = value.replace('\\', '/')
    if os.name != 'nt' and value.lower().startswith('z:/'):
        value = value[2:]
    if (value.startswith('//') or (os.name == 'nt' and value.startswith('/'))
            or re.match(r'^[a-zA-Z]:(?!/)', value)):
        raise ValueError('Ambiguous plugin path')
    path = Path(value)
    relative = (path if path.is_absolute() else target / path).relative_to(root)
    return checked(root, relative.as_posix())


def settings(ini, tag):
    if not regular(ini):
        raise ValueError('Missing managed OptiScaler.ini')
    parser = configparser.ConfigParser(interpolation=None, delimiters=('=',))
    parser.read_string(ini.read_text(encoding='utf-8-sig'))
    sections = {name.casefold(): name for name in parser.sections()}
    if len(sections) != len(parser.sections()) or parser.defaults():
        raise ValueError('Ambiguous OptiScaler.ini')

    def get(section, key):
        value = parser.get(sections.get(section, section), key, fallback='auto').strip()
        if key in ('Path', 'OptiDllPath'):
            # Native paths include literal semicolons and hashes.
            return None if value.casefold() in ('', 'auto') else value
        return re.split(r'\s+[;#]', value)[0].strip().casefold()

    asi = get('plugins', 'LoadAsiPlugins')
    if asi != 'true' and not (asi == 'auto' and tag >= 'nightly-20261221'):
        raise ValueError('Enable LoadAsiPlugins in DLOR OptiScaler first')
    return get('libraries', 'OptiDllPath'), get('plugins', 'Path')


def duplicates(directories, destination, hashes):
    # Check proxy/ASI locations only. A matching foreign file is never adopted.
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in directory.iterdir():
            if path == destination or path.suffix.casefold() not in ('.asi', '.dll'):
                continue
            if (path.stem.casefold().startswith(('mfgunlocker', 'rtxmfg', 'rtx40mfg'))
                    or (path.lstat().st_size == DLL_SIZE and checksum(path) in hashes)):
                raise ValueError(f'Another MFG Unlocker copy may be installed: {path}')


def package_proxy_hash(home, component):
    # DLOR deliberately leaves a byte-identical pre-existing proxy unowned.
    # Its package receipt records the injector hash before the proxy rename.
    archive = component.get('sha256', '')
    if not re.fullmatch('[a-f0-9]{64}', archive):
        raise ValueError('Missing DLOR OptiScaler package digest')
    receipt = checked(home, f'.dlor/cache/dlor-optiscaler/artifacts/packages/{archive}.json')
    if not regular(receipt) or receipt.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('Run DLOR OptiScaler Install to refresh its package receipt')
    package = json.loads(receipt.read_bytes())
    matches = [digest for name, digest in package['files'].items()
               if PurePosixPath(name).name.casefold() == 'optiscaler.dll']
    if package.get('sha256') != archive or len(matches) != 1 or not re.fullmatch('[a-f0-9]{64}', matches[0]):
        raise ValueError('Invalid DLOR OptiScaler package receipt')
    return matches[0]


def destination(home, root, core, path, hashes):
    journal = checked(core, 'state.json')
    if not regular(journal):
        raise ValueError('Install DLOR OptiScaler first')
    state = json.loads(journal.read_bytes())
    if (state.get('version') != 1 or state.get('root') != str(root) or 'transaction' in state
            or state.get('proxy') not in PROXIES or not state.get('components') or not state.get('files')):
        raise ValueError('Expected a complete DLOR OptiScaler installation')
    component = state['components'][0]
    tag = component['tag']
    if (component['repository'] != 'optiscaler/OptiScaler-nightly'
            or not re.fullmatch('nightly-[0-9]{8}', tag) or tag < 'nightly-20261122'):
        raise ValueError('Update DLOR OptiScaler to nightly-20261122 or later')
    target = checked(root, state['target'])
    proxy = checked(target, state['proxy'] + '.dll')
    relative = proxy.relative_to(root).as_posix().casefold()
    records = [record for name, record in state['files'].items() if name.casefold() == relative]
    if len(records) > 1 or (records and 'pending' in records[0]):
        raise ValueError('Ambiguous or incomplete DLOR proxy record')
    expected = records[0]['installed'] if records else package_proxy_hash(home, component)
    if not regular(proxy) or checksum(proxy) != expected:
        raise ValueError('Expected an unchanged DLOR OptiScaler proxy')
    library, plugins = settings(checked(target, 'OptiScaler.ini'), tag)
    support = configured(root, target, library or 'OptiScaler')
    folder = configured(root, target, plugins) if plugins else checked(support, 'plugins')
    if not folder.is_dir():
        raise ValueError('Missing plugins directory. Run DLOR OptiScaler Install first')
    result = checked(folder, PLUGIN)
    if path is not None and path != result:
        raise ValueError('Plugin path changed. Uninstall MFG Unlocker before moving it')
    current = checksum(result)
    if current is not None and current not in hashes:
        raise ValueError(f'Preserving foreign or modified plugin: {result}')
    duplicates({root, target, support, folder, checked(target, 'plugins'), checked(support, 'plugins'),
                checked(target, 'OptiScaler/plugins')}, result, hashes | {DLL_SHA256})
    return result, current


def install(home, root, key, journal, path, hashes):
    core = checked(home, f'.dlor/state/dlor-optiscaler/{key}')
    if not core.is_dir():
        raise ValueError('Install DLOR OptiScaler first')
    # Share the core's game lock, releasing it during network access. Recheck
    # ownership, configuration and duplicate files before changing the game.
    with locked(core):
        result, current = destination(home, root, core, path, hashes)
        record = {'version': 1, 'root': str(root), 'path': result.relative_to(root).as_posix(),
                  'release': VERSION, 'installed': DLL_SHA256}
        if current == DLL_SHA256:
            if len(hashes) > 1:
                publish(journal, json.dumps(record).encode())
            print(f'MFG Unlocker {VERSION} is up to date')
            return
    plugin = payload(home)
    with locked(core):
        if destination(home, root, core, path, hashes) != (result, current):
            raise ValueError('Installation changed during MFG Unlocker acquisition')
        if current is not None:
            publish(journal, json.dumps(dict(record, previous=current)).encode())
            publish(result, plugin)
        else:
            # Never grant ownership before exclusive creation succeeds.
            publish(result, plugin, create=True)
        try:
            publish(journal, json.dumps(record).encode())
        except OSError:
            if current is None and checksum(result) == DLL_SHA256:
                result.unlink()
            raise
        print(f'Installed MFG Unlocker {VERSION}: {result}')


def action(args, log_path):
    return run(args, install)


if __name__ == '__main__':
    sys.exit(_run('mfg-unlocker', 'install', action))
DLOR_PYTHON
