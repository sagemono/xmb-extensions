#!/usr/bin/env python3
"""Makes a new RPCS3 test profile whose dev_flash comes from a firmware file.

usage: make_env.py PUP NAME     makes .work/env/NAME, with the settings and the hard disk of .work/env/cex
"""
import os
import shutil
import sys

import cfw_extract

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES = ROOT + '/.work/env'


def main():
    pup, name = sys.argv[1], os.path.basename(sys.argv[2])
    profile = f'{PROFILES}/{name}'
    if not name or os.path.exists(profile):
        sys.exit(profile + ' exists')

    files, _, unread = cfw_extract.extract(pup, lambda path: os.path.normpath(path).startswith('dev_flash/'))
    if not files or unread:
        sys.exit(f'The firmware file could not be read: {unread}')

    shutil.copytree(PROFILES + '/cex', profile, symlinks=True, ignore=shutil.ignore_patterns('RPCS3.log*'))
    drives = profile + '/config/rpcs3/'
    shutil.rmtree(drives + 'dev_flash')
    for path, data in files.items():
        target = drives + os.path.normpath(path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, 'wb') as f:
            f.write(data)
    print(profile, len(files), 'files')


if __name__ == '__main__':
    main()
