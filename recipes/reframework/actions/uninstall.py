def uninstall(destination):
    if not destination.is_symlink() and not destination.exists():
        print(f'REFramework is not installed: {destination}')
        return
    if not destination.is_symlink() and destination.is_dir():
        raise IsADirectoryError(f'Refusing to remove a directory: {destination}')
    destination.unlink()
    print(f'Uninstalled: {destination}')


def action(args, log_path):
    return run_operation(args, uninstall)
