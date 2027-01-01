#!/usr/bin/env python3
"""Builds the signed files for the normal XMB from a firmware's own modules. install.py calls this.

SRC needs the decrypted xmb_plugin.prx, explore_plugin.prx, kensaku_plugin.prx and xmb_plugin_normal.rco. Stops if any
instruction it wants to change is not what it expects.
"""
import argparse
import hashlib
import os

import rco_addimg
import rco_addlist
import sce
from patch_common import COLUMN_PICTURE, COLUMN_WIDGET, ROOT
from patch_explore import explore_plugin
from patch_keyboard import kensaku_plugin
from patch_xmb import xmb_plugin

MENU = 'xmb://localhost/dev_hdd0/vsh/xmb_ext/column.xml#root'  # written by the app search (src/scan.c)


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def write(path, data):
    with open(path, 'wb') as f:
        f.write(data)


def write_modules(out, modules):
    """{name: module}: writes them as they are and signed"""
    for name, module in modules.items():
        signed = sce.sign(module)
        write(f'{out}/{name}.prx', module)
        write(f'{out}/{name}.sprx', signed)
        print(name, len(module), 'signed', len(signed))


def build_layout(source):
    """xmb_plugin_normal.rco with our column, its icon and the charge of the controller"""
    layout = rco_addlist.add(source, COLUMN_WIDGET)
    layout = rco_addlist.clone(layout, 'battery', 'clock', 'indi_adjust')  # a text just like the clock's; placed by corner.c
    return rco_addimg.add(layout, COLUMN_PICTURE, rco_addimg.gim(ROOT + '/icons/column.png'))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('src')
    parser.add_argument('out')
    parser.add_argument('--network', required=True, metavar='URL', help='menu of the Network column')
    parser.add_argument('--board', required=True, metavar='PAGE,X,Y,WIDTH,HEIGHT,FOLDER,URL', help='the Information Board')
    parser.add_argument('--title', default='Homebrew', help='name of the column')
    parser.add_argument('--test-tv', action='store_true', help='for tests: the TV column is always visible')
    parser.add_argument('--test-start', type=int, default=0, metavar='N', help='for tests: column N is selected at first')
    options = parser.parse_args()
    src, out = options.src, options.out
    os.makedirs(out, exist_ok=True)

    write(out + '/xmb_plugin_normal.rco', build_layout(read(src + '/xmb_plugin_normal.rco')))
    write_modules(out, {
        'xmb_plugin': xmb_plugin(src + '/xmb_plugin.prx', force_tv=options.test_tv),
        'explore_plugin': explore_plugin(src + '/explore_plugin.prx', MENU, options.title, options.network, options.board,
                                         start=options.test_start),
        'kensaku_plugin': kensaku_plugin(src + '/kensaku_plugin.prx'),
    })
    for name in sorted(os.listdir(out)):
        data = read(f'{out}/{name}')
        print(hashlib.sha256(data).hexdigest()[:16], len(data), name)


if __name__ == '__main__':
    main()
