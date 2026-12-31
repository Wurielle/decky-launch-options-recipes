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
