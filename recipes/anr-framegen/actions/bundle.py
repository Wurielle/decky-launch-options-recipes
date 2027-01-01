MANIFEST_VARIABLE = 'DLOR_ANR_MANIFEST'


def action(args, log_path):
    # MFG Unlocker is persistent even when its launch dropdown is set to None.
    if OPERATION == 'install' and args and args[0] and args[0] not in ('-h', '--help'):
        key = hashlib.sha256(os.fsencode(Path(args[0]).resolve(strict=True))).hexdigest()
        if (Path.home() / '.dlor/state/mfg-unlocker' / key / 'state.json').exists():
            raise ValueError('Uninstall MFG Unlocker before installing ANR')
    return run_bundle(args, OPERATION, BUNDLE_REPOSITORY, BUNDLE_REVISION, MANIFEST_SHA256)
