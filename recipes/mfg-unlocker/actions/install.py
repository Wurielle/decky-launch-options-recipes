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
