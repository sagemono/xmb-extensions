#!/usr/bin/env python3
"""Works out maps/*.json again after a change of the addresses in the patch_*.py scripts.
Needs .work/re/493 (Sony's 4.93 CEX modules, decrypted).

usage: make_maps.py DIR...     each with decrypted modules (the folder src or ingame that install.py leaves in out/work)
"""
import os
import sys

from patch_explore import explore_plugin, ingame_column
from patch_xmb import xmb_plugin


def main():
    os.environ['MAKE_MAPS'] = '1'  # patch_common.py then compares the modules and stores the addresses
    for folder in sys.argv[1:]:
        if os.path.exists(folder + '/xmb_plugin.prx'):
            xmb_plugin(folder + '/xmb_plugin.prx')
        if os.path.exists(folder + '/explore_plugin.prx'):
            explore_plugin(folder + '/explore_plugin.prx', 'url', 'title', 'network',
                           'page,0,0,1,1,folder,url')
        if os.path.exists(folder + '/explore_category_network.prx'):
            ingame_column(folder + '/explore_category_network.prx', 'url', 'title')


if __name__ == '__main__':
    main()
