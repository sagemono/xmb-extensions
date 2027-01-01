#!/usr/bin/env python3
"""Builds the in-game half: the column in the XMB that opens over a running game. install.py calls this.

SRC    decrypted modules and layouts from the console's own firmware: xmb_ingame.prx/.rco,
       explore_category_network.prx/.rco (the base of our column), explore_category_game.rco, explore_plugin_full.rco,
       explore_category_sysconf.rco (the wrench)
MENUS  the xmb_ext folder that goes to the console. Its XML files, and those in examples/, decide which of the firmware's
       icons and texts are copied
FLASH  copy of the console's /dev_flash/vsh/resource/explore
OUT    gets xmb_ingame.sprx/.rco (to be remapped) and explore_category_custom.sprx/.rco (loaded from xmb_ext)

Needs Pillow 11.2 or newer.
"""
import argparse
import glob
import os
import re

import rco_addimg
import rco_addlist
import rco_addtext
import rco_icons
import xmlnames
from build_cfw import MENU, read, write, write_modules
from patch_common import COLUMN_PICTURE, COLUMN_WIDGET, CONSOLE_FOLDER, ROOT
from patch_explore import ingame_column
from patch_ingame import xmb_ingame

COLUMN = 'explore_category_custom'
TITLE_TEXT = 'msg_xmb_ext'
WRENCH = 'tex_sett'
# Graphics memory as in Sony's Game column, heap as in its Network column, which is the base of ours
COLUMN_MEMORY = (0x1c4000, 0x80000)


def build_xmb_layout(source, title):
    """xmb_ingame.rco with our column, its icon and its name"""
    layout = rco_addlist.add(source, COLUMN_WIDGET)
    icon = rco_addimg.gim_like(source, 'tex_psn', ROOT + '/icons/column.png')
    layout = rco_addimg.add(layout, COLUMN_PICTURE, icon)
    layout, number = rco_addtext.add(layout, {TITLE_TEXT: title})
    return rco_addlist.set_look(layout, COLUMN_WIDGET, COLUMN_PICTURE, number)


def names_in_menus(menus, flash):
    """returns (icon and text names that our menus and the examples use, links that could not be followed)"""
    files = glob.glob(menus + '/**/*.xml', recursive=True) + glob.glob(ROOT + '/examples/**/*.xml', recursive=True)
    files = [path for path in files if os.path.basename(path) != 'network.xml']
    names, lost = xmlnames.names(files, flash, menus + '/..')
    for path in glob.glob(menus + '/select/*.txt'):  # the choices of the lists
        with open(path, encoding='utf-8') as f:
            names |= set(re.findall(r'\bmsg_[A-Za-z0-9_]+', f.read()))
    return names, lost


def build_column_layout(src, names, module):
    """Sony's in-game Network layout with the icons and texts that our menus need. Texts that neither a menu nor the module
    names are taken out: nothing else can show them, as the module does not build such names from pieces"""
    used = names | {name.decode() for name in re.findall(rb'msg_[A-Za-z0-9_]+', module)}
    layout = read(src + '/explore_category_network.rco')
    layout, unused = rco_addtext.remove(layout, set(rco_addtext.texts(layout)[rco_addtext.ENGLISH]) - used)

    game = read(src + '/explore_category_game.rco')
    layout, icons, no_icons = rco_icons.add(layout, game, set(rco_icons.pictures(game)))
    game_texts = set(rco_addtext.texts(game)[rco_addtext.ENGLISH])
    layout, texts, no_texts = rco_addtext.copy(layout, game, game_texts & used)
    print(len(icons), 'icons and', len(texts), 'texts of the Game column added; left out:', no_icons + no_texts,
          '| unused texts of the base removed:', len(unused))

    if WRENCH in names:
        layout, _, _ = rco_icons.add(layout, read(src + '/explore_category_sysconf.rco'), {WRENCH})
    full = read(src + '/explore_plugin_full.rco')
    layout, icons, no_icons = rco_icons.add(layout, full, {name for name in names if name.startswith('tex_')})
    layout, texts, no_texts = rco_addtext.copy(layout, full, {name for name in names if name.startswith('msg_')})
    print(len(icons), 'icons and', len(texts), 'texts copied; not in the firmware:', no_icons + no_texts)
    return layout


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('src', 'menus', 'flash', 'out'):
        parser.add_argument(name)
    parser.add_argument('--title', default='Homebrew', help='name of the column')
    options = parser.parse_args()
    src, out = options.src, options.out
    os.makedirs(out, exist_ok=True)

    write(out + '/xmb_ingame.rco', build_xmb_layout(read(src + '/xmb_ingame.rco'), options.title))
    column = ingame_column(src + '/explore_category_network.prx', MENU, options.title)
    names, lost = names_in_menus(options.menus, options.flash)
    write(f'{out}/{COLUMN}.rco', build_column_layout(src, names, column))
    print('links not followed:', sorted(lost))
    write_modules(out, {
        'xmb_ingame': xmb_ingame(src + '/xmb_ingame.prx', file=f'{CONSOLE_FOLDER}{COLUMN}.sprx',
                                 layout=f'{CONSOLE_FOLDER}{COLUMN}.rco', memory=COLUMN_MEMORY),
        COLUMN: column,
    })


if __name__ == '__main__':
    main()
