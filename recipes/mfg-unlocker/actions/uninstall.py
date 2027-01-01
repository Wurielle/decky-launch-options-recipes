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
