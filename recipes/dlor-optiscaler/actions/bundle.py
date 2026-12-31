MANIFEST_VARIABLE = 'DLOR_OPTISCALER_MANIFEST'


def action(args, log_path):
    if OPERATION == 'upgrade':
        if args in (['--help'], ['-h']):
            print('Usage: update-nightly.py GAME_DIRECTORY')
            return
        if len(args) != 1 or not args[0] or not Path(args[0]).is_dir():
            raise ValueError(f'missing or invalid game directory: {args!r}')
    # Only the physical command selects the action. These assignments affect
    # the isolated helper and never leak back into the game.
    os.environ.pop('DLOR_OPTISCALER_ACTION', None)
    os.environ.pop('DLOR_OPTISCALER_LATEST', None)
    if OPERATION == 'install':
        os.environ['SteamDeck'] = '0'
    revision = os.environ.setdefault('DLOR_OPTISCALER_SOURCE_REVISION', BUNDLE_REVISION)
    repository = os.environ.setdefault('DLOR_OPTISCALER_SOURCE_REPOSITORY', BUNDLE_REPOSITORY)
    return run_bundle(args, OPERATION, repository, revision, MANIFEST_SHA256)
