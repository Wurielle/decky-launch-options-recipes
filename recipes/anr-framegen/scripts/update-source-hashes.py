#!/usr/bin/env python3
"""Refresh the recipe manifest and entrypoints without accessing the network."""
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
RECIPE = 'anr-framegen'
MODULES = ('loader.py',)


def main():
    build = runpy.run_path(str(HERE.parents[1] / 'shared/build_scripts.py'))
    entries = [(HERE, RECIPE, name, name) for name in ('install', 'uninstall')]
    build['build_bundle'](HERE, RECIPE, MODULES, entries, 'bundle')


if __name__ == '__main__':
    main()
