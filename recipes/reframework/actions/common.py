from pathlib import Path

DLL_NAME = 'dinput8.dll'


def target_directory(value):
    if value:
        target = Path(value)
        if target.is_dir():
            return target.resolve(strict=True)
        if target.is_file() and target.suffix.lower() == '.exe':
            return target.parent.resolve(strict=True)
    raise ValueError(f'Expected an existing game directory or .exe: {value!r}')


def run_operation(args, operation):
    if len(args) != 1 or args[0] in ('-h', '--help'):
        print(f'Usage: {operation.__name__}.py GAME_DIRECTORY_OR_EXE')
        return 0 if args and args[0] in ('-h', '--help') else 2
    operation(target_directory(args[0]) / DLL_NAME)
