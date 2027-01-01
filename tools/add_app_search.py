#!/usr/bin/env python3
"""For makers of firmwares and plugins: adds only the search for app menus to an explore_plugin that already has a column of
its own. Everything else in the module stays as it is.

  python3 tools/add_app_search.py explore_plugin.sprx OUTFOLDER

  python3 tools/add_app_search.py explore_plugin.sprx OUTFOLDER --stock FILE
      if the module is not one of the originals this was made for.
      FILE = Sony's 4.93 explore_plugin.sprx (CEX), to find the places by comparing

Takes .sprx or decrypted .prx, writes both. The column has to load xmb://localhost/dev_hdd0/vsh/xmb_ext/column.xml#root.
See docs/FOR_FIRMWARE_MAKERS.md
"""
import argparse
import os
import sys
import tempfile

import sce
from build_cfw import MENU, read, write
from patch_common import CONSOLE_FOLDER, Module
from patch_explore import add_app_search, add_needs


def read_module(path):
    data = read(path)
    return sce.decrypt(data) if data.startswith(b'SCE\0') else data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('module')
    parser.add_argument('out')
    parser.add_argument('--stock')
    options = parser.parse_args()

    original = read_module(options.module)
    if CONSOLE_FOLDER.encode() + b'apps\0' in original:
        sys.exit('This module has the search already.')
    with tempfile.TemporaryDirectory() as folder:
        path, stock = folder + '/explore_plugin.prx', None
        write(path, original)
        if options.stock:
            stock = folder + '/stock.prx'
            write(stock, read_module(options.stock))
        try:
            module = Module(path, stock)
            add_app_search(module)
            if b'hdmi_control\0' not in original:
                add_needs(module)
        except AssertionError as error:
            sys.exit(f"Nothing was written: the module differs from Sony's at a place that has to be changed {error}")
        result = module.build()

    os.makedirs(options.out, exist_ok=True)
    write(options.out + '/explore_plugin.prx', result)
    write(options.out + '/explore_plugin.sprx', sce.sign(result))
    print(f'{options.out}/explore_plugin.sprx: app search added, {len(result) - len(original)} bytes more (decrypted)')
    address = MENU.removesuffix('#root')
    if address.encode() not in original:
        print(f'Note: the module does not contain the address {address}. Until its column loads that file, the search does '
              'not run.')


if __name__ == '__main__':
    main()
