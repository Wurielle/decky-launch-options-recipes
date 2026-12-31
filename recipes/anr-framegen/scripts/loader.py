#!/usr/bin/env python3
"""ANR FG addon preparation only. Never execute upstream installers or DLLs."""
import hashlib
import copy
import io
import errno
import stat
import tempfile
import json
import base64
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import zipfile


class Refusal(RuntimeError):
    """Unsafe or ambiguous installation; leave the game alone."""


def _windows_lock(fd):
    import msvcrt
    # LK_LOCK stops after ten attempts. Allow a download and extraction to finish.
    deadline = time.monotonic() + 30 * 60
    while True:
        try:
            return msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError as error:
            # The CRT reports a conflicting byte-range lock as EACCES.
            if error.errno != errno.EACCES or getattr(error, 'winerror', None) not in (None, 33):
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Timed out waiting for Windows file lock') from error
            time.sleep(min(0.25, remaining))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def setting_lines(data):
    if b'\x00' in data or len(data) > 4 * 1024 * 1024:
        raise Refusal('unsupported INI encoding or size')
    lines = data.splitlines(keepends=True)
    section = b''
    sections = set()
    found = {}
    for index, line in enumerate(lines):
        header = re.match(rb'^\s*\[([^]]+)\]', line.removeprefix(b'\xef\xbb\xbf'))
        if header:
            section = header[1].strip().lower()
            if section in (b'framegen', b'libraries') and section in sections:
                raise Refusal('duplicate configuration section')
            sections.add(section)
        key = re.match(rb'^\s*([^;#=\s]+)\s*=(.*?)[\r\n]*$', line)
        if key:
            pair = (section, key[1].lower())
            if pair in found and pair in ((b'framegen', b'fginput'), (b'framegen', b'fgoutput'), (b'framegen', b'fgnvngxreplacement'), (b'framegen', b'disablehudless'), (b'libraries', b'optidllpath')):
                raise Refusal('duplicate configuration key')
            found[pair] = (index, key[2].strip())
    return lines, found


OLD_PROVIDER = 'Apex Neural Rendering FG'
PROVIDER = 'Apex Neural Rendering'
HUDLESS_KEY = ((b'DisableHudless', b'false'),)
LEGACY_POLICY = 'anr-fg-two-keys-v1'
HUD_POLICY = 'anr-fg-three-keys-v1'
FRAMEGEN_POLICY = 'anr-fg-four-keys-v1'


def provider(descriptor):
    if not isinstance(descriptor, dict):
        raise Refusal('ownership policy provenance mismatch')
    return OLD_PROVIDER if str(descriptor.get('tag', '')).startswith('FG-V.') else PROVIDER


def selectors(name):
    return ((b'FGInput', b'nvngxfg'), (b'FGNvngxReplacement', name.encode()))


def activation_keys(data, previous, hud_owned, name):
    """Derive replayable writes from journal bytes alone, never launch options."""
    _, found = setting_lines(data)
    keys = selectors(name) + (HUDLESS_KEY if hud_owned else ())
    if previous is None:
        return keys
    # A core rewrite can remove a key or put it back on auto. Keep explicit
    # edits, except for the first acquisition of the third key on B19 upgrade.
    def reset(key):
        current = found.get((b'framegen', key.lower()), (0, b''))[1].lower()
        return (current in (b'', b'auto')
                or (key == b'DisableHudless' and 'owned_hudless' not in previous and 'activation' not in previous)
                or (key == b'FGNvngxReplacement' and name != provider(previous['provenance'])
                    and current == OLD_PROVIDER.lower().encode()))
    return tuple((key, value) for key, value in keys if reset(key))


def framegen_keys(output):
    # Older journals can contain nofg. Replay and restore their exact policy.
    if output not in ('auto', 'nofg'):
        raise Refusal('invalid ANR output policy')
    return selectors(PROVIDER) + HUDLESS_KEY + ((b'FGOutput', output.encode()),)


def configure(data, keys=selectors(PROVIDER)):
    bom = b'\xef\xbb\xbf' if data.startswith(b'\xef\xbb\xbf') else b''
    body = data[len(bom):]
    newline = b'\r\n' if b'\r\n' in body else b'\n'
    for key, value in keys:
        lines, found = setting_lines(body)
        pair = (b'framegen', key.lower())
        if pair in found:
            index = found[pair][0]
            ending = newline if lines[index].endswith(b'\n') else b''
            lines[index] = key + b'=' + value + ending
        else:
            start, end = None, len(lines)
            for index, line in enumerate(lines):
                header = re.match(rb'^\s*\[([^]]+)\]', line)
                if header:
                    if start is not None:
                        end = index
                        break
                    if header[1].strip().lower() == b'framegen':
                        start = index
            if start is None:
                if lines and not lines[-1].endswith(b'\n'):
                    lines[-1] += newline
                lines.append(b'[FrameGen]' + newline)
                end = len(lines)
            elif end and not lines[end - 1].endswith(b'\n'):
                lines[end - 1] += newline
            lines.insert(end, key + b'=' + value + newline)
        body = b''.join(lines)
    return bom + body


def restore_config(current, original, keys=selectors(PROVIDER), *, saved=False):
    installed = configure(original, keys)
    if current == installed:
        return original
    lines, found = setting_lines(current)
    old_lines, old_found = setting_lines(original)
    managed_lines, managed_found = setting_lines(installed)
    for key, value in keys:
        key = key.lower()
        pair = (b'framegen', key)
        if pair in found and (lines[found[pair][0]] == managed_lines[managed_found[pair][0]]
                              or saved and found[pair][1].lower() == value.lower()):
            lines[found[pair][0]] = old_lines[old_found[pair][0]] if pair in old_found else b''
    if not re.search(rb'^\s*\[framegen\]', original.removeprefix(b'\xef\xbb\xbf'), re.I | re.M):
        for index, line in enumerate(lines):
            if re.match(rb'^\s*\[framegen\]', line, re.I):
                end = index + 1
                while end < len(lines) and not re.match(rb'^\s*\[', lines[end]):
                    end += 1
                if not b''.join(lines[index + 1:end]).strip():
                    lines[index:end] = []
                break
    restored = b''.join(lines)
    if not original.endswith(b'\n') and restored.endswith(b'\n'):
        # A delimiter inserted before our appended section is ours only when
        # the remaining last line matches the original last line exactly.
        old_last = original.splitlines()[-1:] or [b'']
        if restored.splitlines()[-1:] == old_last:
            restored = restored.removesuffix(b'\r\n') if restored.endswith(b'\r\n') else restored[:-1]
    return restored


def restore_owned_config(current, state, *, saved=False):
    if 'activation' in state:
        return restore_config(current, decoded(state['activation']), framegen_keys(state['output']), saved=True)
    if 'owned_hudless' in state:
        current = restore_config(current, decoded(state['owned_hudless']), HUDLESS_KEY, saved=saved)
    return restore_config(current, decoded(state['original']), selectors(provider(state['provenance'])), saved=saved)


def activation_baseline(current, previous, *, repair_output=True):
    """Keep earlier rollback values across repairs, but remember displaced menu edits."""
    if previous is None:
        return current
    # A rewritten core template can reset selectors to auto or omit them.
    # Retain their rollback lines when repairing those defaults.
    keys = activation_keys(current, previous, 'owned_hudless' in previous or 'activation' in previous,
                           provider(previous['provenance']))
    if repair_output and 'activation' in previous:
        _, found = setting_lines(current)
        if found.get((b'framegen', b'fgoutput'), (0, b''))[1].lower() in (b'', b'auto'):
            keys += ((b'FGOutput', previous['output'].encode()),)
    return restore_owned_config(configure(current, keys), previous, saved=True)


def validate_baseline(plan, before, previous):
    baseline = activation_baseline(before, previous)
    recorded = decoded(plan['context']['activation'])
    if recorded != baseline:
        # A pending repair written before FGOutput was covered can contain
        # the exact old calculation. Carry the corrected rollback into state.
        if recorded != activation_baseline(before, previous, repair_output=False):
            raise Refusal('pending activation baseline mismatch')
        plan['state']['activation'] = plan['context']['activation'] = encoded(baseline)


def activation_policy(state):
    if 'activation' in state:
        return FRAMEGEN_POLICY
    return HUD_POLICY if 'owned_hudless' in state else LEGACY_POLICY


def linked(path):
    if os.name == 'nt':
        try:
            return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        except FileNotFoundError:
            return False
    return path.is_symlink()


def safe_path(root, relative=''):
    """Windows case-aware containment without resolving controlled symlinks."""
    root = Path(root)
    current = root
    for part in Path(relative).parts:
        if (part in ('.', '..') or '/' in part or '\\' in part or ':' in part or part.endswith((' ', '.'))
                or (os.name == 'nt' and os.path.isreserved(part))):
            raise Refusal('unsafe relative path')
        if current.exists():
            matches = [p for p in current.iterdir() if p.name.casefold() == part.casefold()]
            if len(matches) > 1:
                raise Refusal('case collision')
            current = matches[0] if matches else current / part
        else:
            current = current / part
        if linked(current):
            raise Refusal('symlink target')
    if linked(current):
        raise Refusal('symlink target')
    return current


def system_vulkan_loader():
    """Use the Windows system directory, never PATH, the game or a Wine prefix."""
    if os.name != 'nt':
        return None
    import ctypes
    directory = ctypes.create_unicode_buffer(32768)
    length = ctypes.WinDLL('kernel32').GetSystemDirectoryW(directory, len(directory))
    if 0 < length < len(directory):
        return Path(directory.value) / 'vulkan-1.dll'
    return None


def verify_vulkan_copy(path, size):
    # ANR's native bridge copies vulkan-1.dll beside the provider. Compare
    # bounded bytes without ever loading either DLL or taking ownership.
    reference = system_vulkan_loader()
    if (reference is not None and not linked(reference) and reference.is_file()
            and 0 < size == reference.stat().st_size <= 16 * 1024 * 1024):
        with reference.open('rb') as system, path.open('rb') as candidate:
            data = system.read(size + 1)
            if len(data) == size and candidate.read(size + 1) == data:
                return
    raise Refusal('foreign addon directory: cannot verify anr-vkloader.dll against system vulkan-1.dll')


def check_provider_slot(dest, name, owned=None):
    """Allow only known ANR runtime residue alongside journaled payloads."""
    if not dest.exists():
        return
    if name != PROVIDER or not dest.is_dir():
        raise Refusal('foreign addon directory')
    directory = safe_path(dest, 'dlssg')
    if not directory.exists():
        return  # The unified provider can already contain independent SR/RR.
    if not directory.is_dir():
        raise Refusal('foreign addon directory')
    payload = {(member.split('/')[1], member.count('/') > 1)
               for member in owned or () if member.startswith('dlssg/')}
    count = 0
    for path in directory.iterdir():
        info = path.lstat()
        is_dir = stat.S_ISDIR(info.st_mode)
        if linked(path) or (not is_dir and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)):
            raise Refusal('foreign addon directory: unexpected file or link in dlssg')
        count += 1
        if path.name == 'anr-vkloader.dll' and not is_dir:
            verify_vulkan_copy(path, info.st_size)
        elif path.name == 'bridge':
            if not is_dir or any(path.iterdir()):
                raise Refusal('foreign addon directory: expected an empty bridge directory')
        elif (path.name, is_dir) not in payload and (is_dir or not re.fullmatch(
                r'nr_fg-[0-9]{8}-[0-9]{6}\.log', path.name)):
            raise Refusal('foreign addon directory: unexpected file or directory in dlssg')
    if not count and owned is None:
        raise Refusal('foreign addon directory')


def private_dir(home, relative):
    current = home
    for part in Path(relative).parts:
        current = safe_path(current, part)
        try:
            current.mkdir(mode=0o700)
        except FileExistsError:
            pass
        stat = current.stat()
        if not current.is_dir() or (os.name == 'posix' and (stat.st_uid != os.getuid() or stat.st_mode & 0o022)):
            raise Refusal('unsafe user cache directory')
    if os.name == 'posix' and current.stat().st_mode & 0o077:
        raise Refusal('state cache must be private')
    return current


def scan(root):
    for path in (root, *root.parents):
        if linked(path):
            raise Refusal('symlink game path')
    if not root.is_dir():
        raise Refusal('game directory missing')
    anchors = []
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            entries = os.scandir(directory)
        except PermissionError:
            if directory == root:
                raise
            print('ANR FG: skipping unreadable directory:', repr(str(directory.relative_to(root))))
            continue
        with entries:
            for entry in entries:
                path = Path(entry.path)
                anchor = entry.name.casefold() == 'optiscaler.ini'
                if linked(path):
                    if anchor:
                        raise Refusal('symlink OptiScaler.ini')
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(path)
                elif anchor and entry.is_file(follow_symlinks=False):
                    anchors.append(safe_path(root, path.relative_to(root)))
    if len(anchors) != 1:
        raise Refusal('need exactly one OptiScaler.ini')
    return anchors[0]


def library_root(root, ini):
    _, settings = setting_lines(ini.read_bytes())
    value = settings.get((b'libraries', b'optidllpath'), (0, b'auto'))[1].decode('utf-8')
    if not value or value.casefold() == 'auto':
        selected = safe_path(ini.parent, 'OptiScaler')
    else:
        value = value.replace('\\', '/')
        if os.name == 'nt' and Path(value).is_absolute():
            if not Path(value).is_relative_to(root):
                raise Refusal('OptiDllPath outside game')
            selected = safe_path(root, Path(value).relative_to(root))
            return selected if selected.is_dir() else ini.parent
        if value[:3].casefold() == 'z:/':
            value = value[2:]
        if ':' in value or '..' in value.split('/'):
            raise Refusal('unsupported or traversing OptiDllPath')
        if value.startswith('/'):
            parts = Path(value).parts
            base = root.parts
            if [s.casefold() for s in parts[:len(base)]] != [s.casefold() for s in base]:
                raise Refusal('OptiDllPath outside game')
            selected = safe_path(root, Path(*parts[len(base):]))
        else:
            selected = safe_path(ini.parent, value)
    return selected if selected.is_dir() else ini.parent


def encoded(data):
    return None if data is None else base64.b64encode(data).decode('ascii')


def decoded(data):
    return None if data is None else base64.b64decode(data, validate=True)


def sync_dir(path):
    if os.name == 'nt':
        return  # Windows supports fsync on the temporary file, not directory descriptors.
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data, mode=0o600):
    """Publish synced bytes with exact ordinary permission bits, even at umask 077."""
    fd, temporary = tempfile.mkstemp(prefix='.anr-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            if os.name == 'posix':
                os.fchmod(stream.fileno(), mode & 0o777)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def file_mode(path):
    mode = stat.S_IMODE(path.stat().st_mode)
    # Windows reports writable files as 0666. Keep read-only edits distinct.
    return 0o644 if os.name == 'nt' and mode & stat.S_IWRITE else mode


def file_bytes(path):
    if linked(path) or (path.exists() and not path.is_file()):
        raise Refusal('unsafe file type')
    return path.read_bytes() if path.exists() else None


def check_core(home, root, key, ini):
    """Only reject a proven pre-custom-provider DLOR core, never a version string."""
    journal = safe_path(home, f'.dlor/state/dlor-optiscaler/{key}/state.json')
    if not journal.is_file():
        return
    state = json.loads(journal.read_bytes())
    old_archive = '6bb2e9cd6ac0204c76c974df1c202afb1fc7a765844a9ccf608103557aa595fe'
    if (state.get('root') != str(root) or not state.get('components')
            or state['components'][0].get('sha256') != old_archive):
        return
    proxy = state.get('proxy', '')
    if not re.fullmatch('[a-z0-9]+', proxy):
        return
    path = safe_path(ini.parent, proxy + '.dll')
    record = state['files'].get(path.relative_to(root).as_posix())
    if record and path.is_file():
        with path.open('rb') as stream:
            sha = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                sha.update(block)
            if sha.hexdigest() == record['installed']:
                raise Refusal('OptiScaler nightly-20261025 lacks custom DLSSG providers. '
                              'Run DLOR OptiScaler Install or Nightly Upgrade before ANR.')


def recorded_files(descriptor):
    """Validate private journal provenance, not today's download pin.

    Acquisition still authenticates the current manifest/archive. Removal trusts
    the local ownership record but confines every member to the addon subtree;
    pin changes must not require a growing release allowlist or network access.
    """
    if not isinstance(descriptor, dict):
        raise Refusal('ownership policy provenance mismatch')
    tag = descriptor.get('tag', '')
    if descriptor.get('repository') != 'apex-compute/ANR' or not isinstance(tag, str):
        raise Refusal('ownership policy provenance mismatch')
    if re.fullmatch(r'FG-V\.[A-Za-z0-9][A-Za-z0-9._-]{0,40}', tag):
        asset = 'anr-fg-' + tag.removeprefix('FG-') + '-addon.zip'
    elif re.fullmatch(r'v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}', tag):
        asset = 'anr-' + tag[1:] + '-optiscaler-addon.zip'
    else:
        raise Refusal('ownership policy provenance mismatch')
    if (descriptor.get('asset') != asset or
            descriptor.get('url') != 'https://github.com/apex-compute/ANR/releases/download/' + tag + '/' + asset or
            type(descriptor.get('size')) is not int or not 0 < descriptor['size'] <= 96 * 1024 * 1024 or
            not re.fullmatch(r'[a-f0-9]{64}', str(descriptor.get('sha256', ''))) or
            not re.fullmatch(r'[a-f0-9]{40}', str(descriptor.get('code_revision', '')))):
        raise Refusal('ownership policy provenance mismatch')
    members = descriptor.get('members')
    if not isinstance(members, dict) or not 1 <= len(members) <= 128:
        raise Refusal('ownership policy member provenance mismatch')
    result, seen, total = {}, set(), 0
    for name, item in members.items():
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            raise Refusal('ownership policy member provenance mismatch')
        path = item['path']
        parts = path.split('/')
        legacy_doc = provider(descriptor) == OLD_PROVIDER and path in ('README.txt', 'nr_fg_package.json')
        if (any(not part or part in ('.', '..') or ':' in part or '\\' in part or part.endswith((' ', '.')) for part in parts) or
                path.casefold() in seen or (not legacy_doc and not path.startswith('dlssg/')) or
                name != (path if legacy_doc else provider(descriptor) + '/' + path) or
                type(item.get('size')) is not int or not 0 < item['size'] <= 32 * 1024 * 1024 or
                not re.fullmatch(r'[a-f0-9]{64}', str(item.get('sha256', '')))):
            raise Refusal('ownership policy member provenance mismatch')
        seen.add(path.casefold())
        total += item['size']
        result[path] = item['sha256']
    if total > 48 * 1024 * 1024:
        raise Refusal('ownership policy member size mismatch')
    return result


class Engine:
    def __init__(self, home, manifest, fetch=None):
        self.home = Path(home).resolve(strict=True)
        self.manifest = manifest
        self.fetch = fetch or self.download
        self.cache = private_dir(self.home, '.dlor/cache/anr-framegen')

    def download(self, desc):
        fd, temporary = tempfile.mkstemp(prefix='.download-', dir=self.cache)
        os.close(fd)
        child = None
        try:
            curl = str(Path(os.environ['SystemRoot']) / 'System32/curl.exe') if os.name == 'nt' else 'curl'
            child = subprocess.Popen([curl, '-fL', '--silent', '--show-error', '--connect-timeout', '15',
                                      '--max-time', '180', '--max-filesize', str(desc['size']),
                                      '--proto', '=https', '--proto-redir', '=https', '--max-redirs', '5',
                                      '--tlsv1.2', '-o', temporary, desc['url']],
                                     stdin=subprocess.DEVNULL, close_fds=True, start_new_session=os.name == 'posix')
            if child.wait(timeout=190) != 0:
                raise Refusal('addon download failed')
            with open(temporary, 'rb') as stream:
                return stream.read(desc['size'] + 1)
        finally:
            if child is not None and child.poll() is None:
                if os.name == 'nt':
                    child.kill()
                else:
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait()
            os.unlink(temporary)


    def payload(self):
        desc = self.manifest['downloads']['addon']
        archive_path = safe_path(self.cache, desc['sha256'] + '.zip')
        data = file_bytes(archive_path) or b''
        if len(data) != desc['size'] or digest(data) != desc['sha256']:
            data = self.fetch(desc)
            if len(data) != desc['size'] or digest(data) != desc['sha256']:
                raise Refusal('addon checksum mismatch')
            atomic(archive_path, data)
        result = {}
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            seen = set()
            total = 0
            for info in archive.infolist():
                parts = info.filename.rstrip('/').split('/')
                mode = info.external_attr >> 16
                if (any(not part or part in ('.', '..') or ':' in part or '\\' in part or part.endswith((' ', '.')) for part in parts)
                        or info.filename.casefold() in seen or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or mode & 0o7000 or info.flag_bits & 1):
                    raise Refusal('unsafe archive member')
                seen.add(info.filename.casefold())
                total += info.file_size
                if total > 128 * 1024 * 1024:
                    raise Refusal('archive expanded-size limit')
            recorded_files(desc)
            for name, item in desc['members'].items():
                if archive.getinfo(name).file_size != item['size']:
                    raise Refusal('archive member size mismatch')
                content = archive.read(name)
                if len(content) != item['size'] or digest(content) != item['sha256']:
                    raise Refusal('archive member checksum mismatch')
                result[item['path']] = content
        return result

    def applied(self, index):
        """Post-write observation boundary (overridden by interruption tests)."""

    def validate_state(self, root, state):
        if not isinstance(state, dict) or state.get('schema') != 1 or state.get('root') != str(root):
            raise Refusal('invalid ownership journal')
        ini = safe_path(root, state['ini'])
        dest = safe_path(root, state['dest'])
        name = provider(state['provenance'])
        if ini != scan(root) or dest.name.casefold() != name.casefold() or dest.parent.name.casefold() != 'custom':
            raise Refusal('ownership policy anchor mismatch')
        retained = state.get('previous_provenance', [])
        if (not isinstance(retained, list) or len(retained) > 128
                or any(provider(item) != name for item in retained)):
            raise Refusal('ownership policy retained provenance mismatch')
        sources = [recorded_files(item) for item in [state['provenance'], *retained]]
        expected = set().union(*(set(source) for source in sources))
        if set(state['files']) != expected or any(
                not any(source.get(name) == value and name in source for source in sources)
                for name, value in state['files'].items()):
            raise Refusal('ownership policy provenance mismatch')
        configure(decoded(state['original']))
        if 'owned_hudless' in state:
            configure(decoded(state['owned_hudless']), HUDLESS_KEY)
        if 'activation' in state:
            if name != PROVIDER:
                raise Refusal('activation policy provider mismatch')
            configure(decoded(state['activation']), framegen_keys(state['output']))
        for relative in state['directories']:
            path = safe_path(root, relative)
            if (path != dest.parent and path != dest and
                    (dest not in path.parents or path.relative_to(dest).parts[0].casefold() != 'dlssg')):
                raise Refusal('ownership policy directory mismatch')
        return ini, dest

    def replay(self, root, state_path, pending_path, plan):
        if plan.get('schema') != 1 or plan.get('root') != str(root) or plan.get('policy') != activation_policy(plan['context']):
            raise Refusal('invalid pending transaction policy')
        ini, dest = self.validate_state(root, plan['context'])
        hud_owned = 'owned_hudless' in plan['context']
        action = plan['action']
        if action not in ('install', 'uninstall'):
            raise Refusal('pending transaction policy mismatch')
        prune = plan['context']['directories'] if action == 'uninstall' else []
        if plan['state'] != (plan['context'] if action == 'install' else None):
            raise Refusal('pending state policy mismatch')
        allowed = {safe_path(dest, name): expected for name, expected in plan['context']['files'].items()}
        previous = plan.get('previous')
        prior_files = {}
        migrating = False
        name = provider(plan['context']['provenance'])
        if previous is not None:
            old_ini, old_dest = self.validate_state(root, previous)
            migrating = old_dest != dest
            if action != 'install' or old_ini != ini:
                raise Refusal('pending update policy mismatch')
            if any(previous[key] != plan['context'][key] for key in ('root', 'ini', 'original')):
                raise Refusal('pending update changed original context')
            if migrating:
                if old_dest.parent != dest.parent or provider(previous['provenance']) != OLD_PROVIDER or name != PROVIDER:
                    raise Refusal('pending provider migration mismatch')
                prune = [p for p in previous['directories'] if safe_path(root, p) != dest.parent]
            if not (set(previous['directories']) - set(prune)) <= set(plan['context']['directories']):
                raise Refusal('pending update dropped directory ownership')
            if 'owned_hudless' in previous and previous['owned_hudless'] != plan['context'].get('owned_hudless'):
                raise Refusal('pending update changed HUD ownership baseline')
            if 'activation' in previous and 'activation' not in plan['context']:
                raise Refusal('pending update dropped activation policy')
            prior_files = {safe_path(old_dest, path): expected for path, expected in previous['files'].items()}
        if plan['prune'] != prune:
            raise Refusal('pending directory policy mismatch')
        operations = []
        seen = set()
        for operation in plan['operations']:
            path = safe_path(root, operation['path'])
            current = file_bytes(path)
            before, after = decoded(operation['before']), decoded(operation['after'])
            if path in seen:
                raise Refusal('duplicate pending operation policy')
            seen.add(path)
            if path == ini:
                if action == 'install' and plan['policy'] == FRAMEGEN_POLICY:
                    expected = configure(before, framegen_keys(plan['context']['output']))
                    validate_baseline(plan, before, previous)
                elif action == 'install':
                    acquiring_hud = hud_owned and (previous is None or 'owned_hudless' not in previous)
                    if acquiring_hud and decoded(plan['context']['owned_hudless']) != before:
                        raise Refusal('pending HUD acquisition baseline mismatch')
                    expected = configure(before, activation_keys(before, previous, hud_owned, name))
                    # Older interrupted two-to-three-key upgrades only wrote HUD.
                    if previous is not None and name == OLD_PROVIDER and acquiring_hud and after == configure(before, HUDLESS_KEY):
                        expected = after
                else:
                    expected = restore_owned_config(before, plan['context'], saved=plan.get('saved_selectors', False))
                if after != expected:
                    raise Refusal('pending INI write violates activation policy')
            elif migrating and path in prior_files:
                if before is None or digest(before) != prior_files[path] or after is not None:
                    raise Refusal('pending migration removed a foreign file')
            elif (migrating and path == safe_path(dest, 'dlssg/nr_fg.ini') and after is not None
                  and (digest(after) != allowed.get(path) or 'preference_sha256' in operation)):
                # The only non-release bytes we may copy are the user's old FG
                # preferences, into an empty slot. Never delete their original.
                source = safe_path(old_dest, 'dlssg/nr_fg.ini')
                if (before is not None or source not in prior_files or path not in allowed
                        or source in {safe_path(root, op['path']) for op in plan['operations']}):
                    raise Refusal('pending FG preference migration mismatch')
                # The retained B19 source can change independently. Older plans
                # have no digest, so require either the applied copy or the source.
                if 'preference_sha256' in operation:
                    if operation['preference_sha256'] != digest(after):
                        raise Refusal('pending FG preference snapshot checksum mismatch')
                elif current != after and after != file_bytes(source):
                    raise Refusal('pending FG preference migration mismatch')
            elif path not in allowed or (action == 'install' and (
                    after is None or digest(after) != allowed[path] or
                    (before is not None and digest(before) != prior_files.get(path)))) or (action == 'uninstall' and (after is not None or before is None or digest(before) != allowed[path])):
                raise Refusal('pending file write violates addon-only policy')
            before_mode = operation.get('before_mode')
            if before is not None and (type(before_mode) is not int or not 0 <= before_mode <= 0o7777):
                raise Refusal('pending transaction lacks valid permission policy')
            if path != ini:
                if (before is not None and before_mode != 0o644) or (after is not None and operation['mode'] != 0o644):
                    raise Refusal('pending payload permission policy mismatch')
                current_mode = file_mode(path) if current is not None else None
                if (current, current_mode) not in ((before, before_mode), (after, operation['mode'] if after is not None else None)):
                    raise Refusal('foreign edit conflicts with pending transaction')
            if current not in (before, after):
                raise Refusal('foreign edit conflicts with pending transaction')
            operations.append((operation, path, current, after))
        if action == 'install' and plan['policy'] == FRAMEGEN_POLICY and ini not in seen:
            current = file_bytes(ini)
            if current != configure(current, framegen_keys(plan['context']['output'])):
                raise Refusal('pending activation baseline mismatch')
            validate_baseline(plan, current, previous)
        if previous is not None and any(path not in seen and prior_files.get(path) != expected
                                        for path, expected in allowed.items()):
            raise Refusal('pending update dropped file ownership')
        if action == 'install' and name == PROVIDER:
            # A pending transaction may outlive the original residue checks.
            check_provider_slot(dest, name, plan['context']['files'])
        # Preflight every operation before changing anything. Never blindly replay.
        for index, (operation, path, current, after) in enumerate(operations):
            path = safe_path(root, operation['path'])
            current = file_bytes(path)
            current_mode = file_mode(path) if current is not None else None
            if path != ini and (current, current_mode) not in (
                    (decoded(operation['before']), operation['before_mode']),
                    (after, operation['mode'] if after is not None else None)):
                raise Refusal('foreign edit occurred after transaction preflight')
            if current not in (decoded(operation['before']), after):
                raise Refusal('foreign edit occurred after transaction preflight')
            if current != after:
                if after is None:
                    path.unlink()
                    sync_dir(path.parent)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    # Setting-only replacement retains a chmod made since planning.
                    mode = operation['mode']
                    if path == ini:
                        assert current_mode is not None
                        mode = current_mode
                    atomic(path, after, mode)
                self.applied(index)
        for relative in sorted(plan['prune'], key=lambda p: len(Path(p).parts), reverse=True):
            path = safe_path(root, relative)
            if path.is_dir():
                try:
                    path.rmdir()
                    sync_dir(path.parent)
                except OSError as error:
                    if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                        raise
        atomic(state_path, json.dumps(plan['state'], sort_keys=True).encode())
        pending_path.unlink()
        sync_dir(pending_path.parent)

    def run(self, action, root):
        if action not in ('install', 'uninstall'):
            raise Refusal('invalid action')
        # Steam's selected installation may be reached through library aliases.
        # Canonicalize only this trusted root, before discovery/lock/journal keys;
        # paths discovered beneath it still use symlink-rejecting validation.
        root = Path(root).resolve(strict=True)
        scan(root)
        key = digest(os.fsencode(root))
        state_path = safe_path(self.cache, key + '.json')
        pending_path = safe_path(self.cache, key + '.pending.json')
        lock_path = safe_path(self.cache, key + '.lock')
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(fd, 'r+b') as lock:
            if os.name == 'nt':
                _windows_lock(fd)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX)
            ini = scan(root)
            raw = file_bytes(pending_path)
            if raw is not None:
                self.replay(root, state_path, pending_path, json.loads(raw))
            raw = file_bytes(state_path)
            state = json.loads(raw) if raw is not None else None
            name = provider(self.manifest['downloads']['addon'])
            migrating = False
            if state:
                _, dest = self.validate_state(root, state)
                if action == 'install' and library_root(root, ini) != dest.parent.parent:
                    raise Refusal('OptiDllPath changed while addon is owned')
                migrating = action == 'install' and provider(state['provenance']) != name
                if migrating:
                    old_dest = dest
            else:
                if action == 'uninstall':
                    print('ANR FG: no owned addon; nothing to remove')
                    return
            if not state or migrating:
                dest = safe_path(library_root(root, ini), 'custom/' + name)
                check_provider_slot(dest, name)
            elif action == 'install' and name == PROVIDER:
                check_provider_slot(dest, name, state['files'])
            operations = []
            previous = copy.deepcopy(state)
            def change(path, after, mode=0o644, *, preference_sha256=None):
                before = file_bytes(path)
                if before != after:
                    operations.append({'path': str(path.relative_to(root)), 'before': encoded(before),
                                       'before_mode': file_mode(path) if before is not None else None,
                                       'after': encoded(after), 'mode': mode})
                    if preference_sha256 is not None:
                        operations[-1]['preference_sha256'] = preference_sha256
            if action == 'uninstall':
                assert state is not None
                current = ini.read_bytes()
                restored = restore_owned_config(current, state, saved=True)
                change(ini, restored, stat.S_IMODE(ini.stat().st_mode))
                for name, expected in state['files'].items():
                    path = safe_path(dest, name)
                    content = file_bytes(path)
                    if content is not None and digest(content) == expected and file_mode(path) == 0o644:
                        change(path, None)
                    elif content is not None:
                        print('ANR FG: retaining modified owned file:', repr(str(path.relative_to(root))))
                prune = state['directories']
                after_state = None
            else:
                check_core(self.home, root, key, ini)
                current = ini.read_bytes()
                hud_owned = self.manifest.get('activation_policy') == HUD_POLICY or (
                    previous is not None and 'owned_hudless' in previous)
                full_activation = self.manifest.get('activation_policy') == FRAMEGEN_POLICY and name == PROVIDER
                if migrating:
                    state = None
                payload = self.payload()
                if state is None or name == PROVIDER:
                    check_provider_slot(safe_path(root, dest.relative_to(root)), name, state and state['files'])
                files = dict(state['files']) if state else {}
                for member, content in payload.items():
                    path = safe_path(dest, member)
                    before = file_bytes(path)
                    if (not state or member not in state['files']) and before is not None:
                        raise Refusal('foreign file collides with addon update')
                    preference_sha256 = None
                    if migrating and member == 'dlssg/nr_fg.ini' and member in previous['files']:
                        preferences = file_bytes(safe_path(old_dest, member))
                        if preferences is not None and digest(preferences) != previous['files'][member]:
                            content = preferences
                            preference_sha256 = digest(preferences)
                    if before is None or (state and digest(before) == state['files'].get(member)
                                          and file_mode(path) == 0o644):
                        change(path, content, preference_sha256=preference_sha256)
                        files[member] = digest(content)
                if state is None:
                    directories = set()
                    for operation in operations:
                        path = safe_path(root, operation['path']).parent
                        while path != root and not path.exists():
                            directories.add(str(path.relative_to(root)))
                            path = path.parent
                    state = {'schema': 1, 'root': str(root), 'ini': str(ini.relative_to(root)),
                             'dest': str(dest.relative_to(root)), 'original': encoded(current),
                             'files': {name: digest(content) for name, content in payload.items()},
                             'directories': sorted(directories),
                             'provenance': self.manifest['downloads']['addon']}
                    if migrating:
                        state['original'] = previous['original']
                        if 'owned_hudless' in previous:
                            state['owned_hudless'] = previous['owned_hudless']
                        state['directories'].extend(p for p in previous['directories']
                                                    if safe_path(root, p) == dest.parent)
                else:
                    # Preserve the original INI baseline and modified payload claims;
                    # never relabel an unchanged old DLL as a new-release DLL.
                    state = copy.deepcopy(state)
                    state['files'] = files
                    current_desc = self.manifest['downloads']['addon']
                    prior = state.get('previous_provenance', [])
                    if state['provenance'] != current_desc and state['provenance'] not in prior:
                        prior = [*prior, state['provenance']]
                    state['provenance'] = current_desc
                    expected = {item['path']: item['sha256'] for item in current_desc['members'].values()}
                    if files != expected:
                        state['previous_provenance'] = [item for item in prior if any(
                            files.get(name) == value and expected.get(name) != value
                            for name, value in recorded_files(item).items())]
                    else:
                        state.pop('previous_provenance', None)
                    directories = set(state['directories'])
                    for operation in operations:
                        path = safe_path(root, operation['path']).parent
                        while path != root and not path.exists():
                            directories.add(str(path.relative_to(root)))
                            path = path.parent
                    state['directories'] = sorted(directories)
                if full_activation:
                    # Explicit ANR Install runs after core presets. Capture their
                    # values for Uninstall, then apply our provider's four keys.
                    state['activation'] = encoded(activation_baseline(current, previous))
                    state['output'] = 'auto'
                    keys = framegen_keys(state['output'])
                else:
                    keys = activation_keys(current, previous, hud_owned, name)
                if hud_owned and 'owned_hudless' not in state:
                    # Acquire only this newly required key at today's displaced value.
                    state['owned_hudless'] = encoded(current)
                if scan(root) != ini or file_bytes(ini) != current:
                    raise Refusal('OptiScaler.ini changed during addon acquisition')
                change(ini, configure(current, keys),
                       stat.S_IMODE(ini.stat().st_mode))
                after_state, prune = state, []
                if migrating:
                    # Install new files, switch the selector, then retire only
                    # unchanged old files. Both roots belong to one replay plan.
                    for member, expected in previous['files'].items():
                        path = safe_path(old_dest, member)
                        content = file_bytes(path)
                        if content is not None and digest(content) == expected and file_mode(path) == 0o644:
                            change(path, None)
                    prune = [p for p in previous['directories'] if safe_path(root, p) != dest.parent]
            plan = {'schema': 1, 'root': str(root), 'operations': operations,
                    'policy': activation_policy(state), 'action': action, 'context': state,
                    'prune': prune, 'state': after_state}
            if action == 'install' and previous is not None:
                plan['previous'] = previous
            if action == 'uninstall':
                # Legacy pending plans keep their exact-line restoration rule.
                plan['saved_selectors'] = True
            atomic(pending_path, json.dumps(plan, sort_keys=True).encode())
            self.replay(root, state_path, pending_path, plan)
            if action == 'install' and full_activation:
                print('ANR FG: applied', ', '.join(f'{k.decode()}={v.decode()}' for k, v in keys))
            print('ANR FG:', action, 'complete')


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ('install', 'uninstall'):
        raise Refusal('usage: loader.py install|uninstall GAME_DIRECTORY')
    raw = Path(os.environ['DLOR_ANR_MANIFEST']).read_bytes()
    expected = os.environ['DLOR_ANR_MANIFEST_SHA256']
    if not re.fullmatch(r'[a-f0-9]{64}', expected) or digest(raw) != expected:
        raise Refusal('manifest authentication failed')
    manifest = json.loads(raw)
    if manifest.get('schema') != 1 or digest(Path(__file__).read_bytes()) != manifest['runtime']['loader.py']:
        raise Refusal('runtime authentication failed')
    Engine(Path.home(), manifest).run(sys.argv[1], sys.argv[2])


if __name__ == '__main__':
    def interrupted(number, _frame):
        raise SystemExit(128 + number)
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    if hasattr(signal, 'SIGHUP'):
        signal.signal(signal.SIGHUP, interrupted)
    try:
        main()
    except Exception as error:
        print('ANR FG preparation failed; game runner may continue:', type(error).__name__, str(error), file=sys.stderr)
        sys.exit(1)
