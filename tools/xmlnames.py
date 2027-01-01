"""Lists the icon and text names (tex_*, msg_*) that a set of XMB menus can show, following links into other files view by view.

usage: xmlnames.py EXPLORE_DIR FILE.xml...     EXPLORE_DIR = the console's /dev_flash/vsh/resource/explore
"""
import os
import re
import sys


def local_path(address, flash, hdd):
    """where the file behind a link (xmb://localhost/...) is on this computer, or None"""
    path = address.replace('xmb://localhost/', '', 1).replace('%flash', flash)
    if os.path.isabs(path) and not path.startswith('/dev_'):
        return path
    if hdd and 'dev_hdd0/' in path:
        return os.path.join(hdd, path.split('dev_hdd0/', 1)[1])
    if 'resource/explore/' in path:
        return os.path.join(flash, path.split('resource/explore/', 1)[1])
    return None


def names(files, flash, hdd=None):
    """returns (names, links that could not be followed)"""
    found, lost, done = set(), set(), set()
    waiting = [(os.path.realpath(path), None) for path in files]  # (file, view in it or None for all)
    while waiting:
        place = waiting.pop()
        if place in done:
            continue
        done.add(place)
        path, view = place
        with open(path, encoding='utf-8', errors='replace') as f:
            text = re.sub(r'<!--.*?-->', '', f.read(), flags=re.S)
        if view:
            match = re.search(r'<View\s+id="%s".*?</View>' % re.escape(view), text, re.S)
            if not match:
                lost.add(f'{path}#{view}')
                continue
            text = match[0]

        found |= set(re.findall(r'\b(?:tex|msg)_[A-Za-z0-9_]+', text))
        for link in re.findall(r'src="([^"]*)"', text):
            if '#' not in link:
                continue
            address, target = link.split('#', 1)
            if not address:
                waiting.append((path, target))
                continue
            other = local_path(address, flash, hdd)
            if other and os.path.exists(other):
                waiting.append((os.path.realpath(other), target))
            else:
                lost.add(link)
    return found, lost


def main():
    found, lost = names(sys.argv[2:], sys.argv[1])
    print(len(found), 'names')
    print('\n'.join(sorted(found)))
    print('not followed:', sorted(lost))


if __name__ == '__main__':
    main()
