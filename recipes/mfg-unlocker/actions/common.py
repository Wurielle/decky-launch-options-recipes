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
