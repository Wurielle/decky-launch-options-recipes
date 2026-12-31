#!/usr/bin/env python3
"""Refresh the recipe manifest and entrypoints without accessing the network."""
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
RECIPE = 'dlor-optiscaler'
MODULES = ('loader.py', 'installer.py', 'artifacts.py', 'game_discovery.py',
           'update_optiscaler_config.py', 'nightly.py')


def main():
    build = runpy.run_path(str(HERE.parents[1] / 'shared/build_scripts.py'))
    entries = [(HERE, RECIPE, name, name) for name in ('install', 'uninstall')]
    nightly = HERE.parents[1] / 'optiscaler/scripts'
    if nightly.is_dir():
        entries.append((nightly, 'optiscaler', 'update-nightly', 'upgrade'))
    build['build_bundle'](HERE, RECIPE, MODULES, entries, 'source')


if __name__ == '__main__':
    main()
