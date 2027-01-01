#!/usr/bin/env python3
"""Copies a finished set (made by install.py) to the PS3, sets the webMAN remaps and reloads the XMB.
Needs webMAN MOD running on the console (its FTP and web server).

  tools/deploy.py            upload what changed, remap, check, reload the XMB
  tools/deploy.py --remap    after a restart of the PS3: only remap and reload (webMAN forgets remaps)
  tools/deploy.py --check    only show what would be done
  tools/deploy.py --remove   take XMB Extensions off the PS3: remaps, then files. Restart the PS3 afterwards.
                             Asks before it deletes your settings, texts and app files
                             (--all: delete them too, --keep: keep them)

Without --remove it never deletes other files on the console (settings such as infoboard/off stay) and never changes a line
of a settings.txt that is there; names it does not have yet are added at its end. Texts typed on the console (input/) stay
as they are. A file there that this script did not
upload itself is saved to DIR/previous/from_console first.
"""
import argparse
import ftplib
import hashlib
import json
import os
import re
import sys
import time
import urllib.request

from ps3ftp import Link

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = '/dev_hdd0/vsh/xmb_ext'
COLUMN = TARGET + '/column.xml'  # our explore_plugin writes it whenever it starts
MODULES = '/dev_flash/vsh/module/'
LAYOUTS = '/dev_flash/vsh/resource/'

# files that webMAN shows to the XMB in place of the firmware's: {name: folder of the original}
NORMAL_FILES = {
    'explore_plugin.sprx': MODULES,
    'xmb_plugin.sprx': MODULES,
    'kensaku_plugin.sprx': MODULES,
    'xmb_plugin_normal.rco': LAYOUTS,
}
# for the XMB over a running game (tools/build_ingame.py)
INGAME_FILES = {
    'xmb_ingame.sprx': MODULES,
    'xmb_ingame.rco': LAYOUTS,
}
INGAME_COLUMN = ['explore_category_custom.sprx', 'explore_category_custom.rco']
# only if the firmware has xai_plugin: its texts repaired (tools/rco_level.py)
XAI_LAYOUT = {'xai_plugin.rco': LAYOUTS}

RELOAD_TIMEOUT = 100  # seconds
ASK_AGAIN_AFTER = 40
SAVED_CHOICE = rb'\d\d\r?\n'  # first line of a list of choices that keeps its number in the file


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path):
    with open(path, 'rb') as f:
        return f.read()


def save_copy(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def plain_text(html):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', html))


class WebMan:
    """webMAN's web server"""

    def __init__(self, host):
        self.host = host

    def get(self, path, timeout=10):
        with urllib.request.urlopen(f'http://{self.host}{path}', timeout=timeout) as answer:
            return answer.read().decode('utf-8', 'replace')

    def shows_xmb(self):
        return '(XMB)' in plain_text(self.get('/cpursx.ps3'))

    def reload_xmb(self):
        try:
            self.get('/reloadxmb.ps3')
        except OSError:
            pass

    # webMAN's own FTP and web server keep showing the original file, so its answer is the only check of a remap

    def remap(self, original, replacement):
        """returns whether webMAN confirmed it"""
        answer = plain_text(self.get(f'/remap.ps3{original}&to={replacement}'))
        return f'Remap: {original} To: {replacement}' in answer

    def unmap(self, original):
        return f'Unmap: {original}' in plain_text(self.get('/unmap.ps3' + original))


class Console(Link):
    """FTP to the console; what is not there is None"""

    def read_if_there(self, path):
        try:
            return self.read(path)
        except ftplib.error_perm:
            return None

    def stamp_if_there(self, path):
        try:
            return self.stamp(path)
        except ftplib.error_perm:
            return None

    def delete_if_there(self, path):
        try:
            self.delete(path)
            return True
        except ftplib.error_perm:
            return False

    def walk(self, path):
        """returns (files, folders), the inner folders first"""
        files, folders = [], []
        for name, is_folder in self.list(path):
            entry = f'{path}/{name}'
            if is_folder:
                inner_files, inner_folders = self.walk(entry)
                files += inner_files
                folders += inner_folders + [entry]
            else:
                files.append(entry)
        return files, folders


def with_new_names(existing, new):
    """settings.txt of the console with the names it does not have yet at its end"""
    def names(content):
        return {line.split(b'=')[0]: line.rstrip(b'\r') for line in content.split(b'\n')
                if b'=' in line and not line.startswith(b'#')}

    known = names(existing)
    added = [line for name, line in names(new).items() if name not in known]
    if not added:
        return existing
    print('settings.txt: added', *[line.decode() for line in added])
    if existing and not existing.endswith(b'\n'):
        existing += b'\n'
    return existing + b''.join(line + b'\n' for line in added)


def is_typed_text(name):
    """a text entry: its file is written by the XMB when the user types something"""
    return name.startswith('input/') and name != 'input/README.txt'


class Deployment:
    def __init__(self, folder, host):
        self.folder = folder
        self.source = folder + '/xmb_ext'
        self.state_path = folder + '/.deployed.json'
        self.host = host
        self.webman = WebMan(host)
        with open(folder + '/build.json') as f:
            self.build = json.load(f)
        self.files = {}  # {path in xmb_ext: path on this computer}
        for path, _, names in os.walk(self.source):
            for name in names:
                file = os.path.join(path, name)
                self.files[os.path.relpath(file, self.source)] = file
        self.state = {}  # what was uploaded: {path in xmb_ext: {'sha': of our file, 'remote': stamp on the console}}
        if os.path.exists(self.state_path):
            with open(self.state_path) as f:
                self.state = json.load(f)
        self.made_folders = {'/dev_hdd0'}

    def save_state(self):
        with open(self.state_path, 'w') as f:
            json.dump(self.state, f, indent=1)

    # ---- upload ----

    def files_to_remap(self):
        """{name: folder of the original}"""
        result = dict(NORMAL_FILES)
        ingame = [name for name in [*INGAME_FILES, *INGAME_COLUMN] if name in self.files]
        if len(ingame) == len(INGAME_FILES) + len(INGAME_COLUMN):
            result |= INGAME_FILES
        elif ingame:
            sys.exit(f'Only a part of the in-game files is in {self.source}: ' + ', '.join(ingame))
        if 'xai_plugin.rco' in self.files:
            result |= XAI_LAYOUT
        missing = [name for name in result if name not in self.files]
        if missing:
            sys.exit(f'Missing in {self.source}: ' + ', '.join(missing))
        return result

    def check_firmware(self, console, remapped):
        """the console's own files have to be those the set was built from. webMAN's FTP shows the originals also while remaps
        are active"""
        other = [path for path, known in self.build['originals'].items()
                 if os.path.basename(path) in remapped and sha256(console.read_if_there(path) or b'') != known]
        if other:
            sys.exit(f'These files were built for {self.build["firmware"]}, but this console has other versions of: '
                     + ', '.join(other) + '. Nothing was changed. Run install.py with the address of this console.')

    def changed_files(self, console):
        """[(path, content)] of what may differ on the console"""
        result = []
        for name, file in sorted(self.files.items(), key=lambda item: (item[0] != 'settings.txt', item)):
            data = read_file(file)
            known = self.state.get(name)
            if (not known or known['sha'] != sha256(data)
                    or known['remote'] != console.stamp_if_there(f'{TARGET}/{name}')):
                result.append((name, data))
        return result

    def make_folder(self, console, path):
        if path in self.made_folders:
            return
        self.make_folder(console, os.path.dirname(path))
        try:
            console.make_folder(path)
        except ftplib.error_perm:
            pass  # it exists
        self.made_folders.add(path)

    def settings_to_upload(self, console, data):
        """settings.txt belongs to the user: only names it does not have are added. None: nothing to do"""
        path = TARGET + '/settings.txt'
        existing = console.read_if_there(path)
        if existing is not None:
            merged = with_new_names(existing, data)
            return None if merged == existing else merged
        if console.read_if_there(path + '.new') is not None:  # power failed while it was saved (src/keys.h)
            console.rename(path + '.new', path)
            return None
        return data

    def upload(self, console, name, data):
        """returns whether the file on the console changed"""
        if name == 'settings.txt':
            data = self.settings_to_upload(console, data)
            if data is None:
                return False
        path = f'{TARGET}/{name}'
        self.make_folder(console, os.path.dirname(path))
        existing = console.read_if_there(path)
        if existing is not None and is_typed_text(name):
            return False

        if (name.startswith('select/') and existing and re.match(SAVED_CHOICE, existing) and re.match(SAVED_CHOICE, data)
                and int(existing[:2]) < data.count(b'\n') - 1):
            data = existing[:2] + data[2:]  # a choice made on the console stays
        if existing == data:
            return False
        if existing is not None and sha256(existing) != self.state.get(name, {}).get('sha'):
            save_copy(f'{self.folder}/previous/from_console/{sha256(existing)[:8]}/{name}', existing)

        # the whole file first, then swap: a broken transfer never replaces a good file
        console.write(path + '.new', data)
        if console.read_if_there(path + '.new') != data:
            sys.exit(f'{name}: the copy on the console differs. Nothing was replaced; run this again.')
        if existing is not None:
            console.delete(path)
        console.rename(path + '.new', path)
        return True

    def upload_all(self, console, changed):
        uploaded = 0
        for name, data in changed:
            if self.upload(console, name, data):
                uploaded += 1
                print('uploaded', name)
            self.state[name] = {'sha': sha256(data), 'remote': console.stamp_if_there(f'{TARGET}/{name}')}
            self.save_state()

        # the switch that hides the Information Board came with an earlier set that had none
        switch = 'infoboard/off'
        if 'infoboard/rss.swf' in self.files and switch not in self.files and switch in self.state:
            console.delete_if_there(f'{TARGET}/{switch}')
            del self.state[switch]
            self.save_state()
        print(f'{uploaded} uploaded, {len(self.files) - uploaded} already there')

    def install(self, only_check, only_remap, reload):
        remapped = self.files_to_remap()
        console = Console(self.host)
        self.check_firmware(console, remapped)
        with open(self.folder + '/host.txt', 'w') as f:
            f.write(self.host + '\n')

        changed = self.changed_files(console)
        if only_check:
            print(f'XMB Extensions {self.build.get("version", "?")} for {self.build["firmware"]}: {len(self.files)} files, '
                  f'{len(changed)} to upload or compare:', *[name for name, _ in changed], sep='\n  ')
            return
        if only_remap:
            old = [name for name, _ in changed if name in remapped]
            if old:
                sys.exit('These are not up to date on the console, run without --remap: ' + ', '.join(old))
        else:
            self.upload_all(console, changed)
        stamp_before = console.stamp_if_there(COLUMN)
        console.close()

        failed = [name for name, folder in remapped.items()
                  if not self.webman.remap(folder + name, f'{TARGET}/{name}')]
        if failed:
            sys.exit('webMAN did not confirm the remap of: ' + ', '.join(failed) + '. The XMB was not reloaded.')
        if not reload:
            print(f'{len(remapped)} remaps confirmed by webMAN. Not reloaded: start any game and quit it to the XMB.')
            return
        print(f'{len(remapped)} remaps confirmed by webMAN, reloading the XMB')
        self.reload(stamp_before)

    def reload(self, stamp_before):
        """a new column.xml is the proof that our explore_plugin is running"""
        self.webman.reload_xmb()
        start = time.time()
        asked_again = False
        time.sleep(5)
        while time.time() - start < RELOAD_TIMEOUT:
            try:
                console = Console(self.host)
                console.open()
                stamp = console.stamp_if_there(COLUMN)
                console.close()
                if stamp and stamp != stamp_before:
                    print(f'XMB Extensions is running (after {time.time() - start:.0f} s)')
                    return
                if not asked_again and time.time() - start > ASK_AGAIN_AFTER and self.webman.shows_xmb():
                    asked_again = True
                    print('Not reloaded yet, asking webMAN once more')
                    self.webman.reload_xmb()
            except (OSError, EOFError, ftplib.Error):
                pass
            time.sleep(2)
        sys.exit(f'XMB Extensions has not started within {RELOAD_TIMEOUT} s. If the PS3 shows the XMB and reacts, webMAN did '
                 'not reload it: start any game and quit it. If the screen stays black, restart the PS3, which brings back '
                 'the normal XMB, and then run: python3 tools/deploy.py --remap')

    # ---- remove ----

    def is_ours(self, console, path):
        """made by XMB Extensions or copied there by this script, and not changed on the console"""
        name = path.removeprefix(TARGET + '/')
        top = name.split('/')[0]
        if name in ('column.xml', 'settings.txt.new', 'infoboard/off') or top == 'select':
            return True
        if name == 'settings.txt' or top == 'apps' or is_typed_text(name):
            return False
        if name in self.state:
            return self.state[name]['remote'] == console.stamp_if_there(path)
        return name in self.files and console.read_if_there(path) == read_file(self.files[name])

    def save_copies(self, console, paths):
        """of files that are going to be deleted"""
        folder = f'{self.folder}/previous/removed_{time.strftime("%Y-%m-%d_%H%M%S")}'
        for path in paths:
            data = console.read_if_there(path)
            if data is None:
                sys.exit(f'{path} could not be read, so there is no copy. Nothing was removed.')
            save_copy(folder + path.removeprefix(TARGET), data)
        if paths:
            print('Copies saved in', folder)

    def remove(self, only_check, delete_all, keep):
        console = Console(self.host)
        if (os.path.basename(TARGET), True) not in console.list(os.path.dirname(TARGET)):
            print(f'{TARGET} is not on this PS3: nothing to remove.')
            return
        files, folders = console.walk(TARGET)
        ours, yours = [], []
        for path in files:
            (ours if self.is_ours(console, path) else yours).append(path)
        print(f'{len(files)} files in {TARGET}. Yours, or not copied there by this script:',
              *[path.removeprefix(TARGET + '/') for path in yours] or ['none'], sep='\n  ')
        if only_check:
            console.close()
            return

        if yours and not delete_all and not keep:
            if sys.stdin.isatty():
                answer = input('Delete these too? A copy is saved on this computer first. [y/N] ')
                delete_all = answer.strip().lower() in ('y', 'yes')
            else:
                print('They stay on the PS3 (--all deletes them too).')
        if delete_all:
            self.save_copies(console, yours)
        console.close()

        remapped = NORMAL_FILES | INGAME_FILES | XAI_LAYOUT
        failed = [name for name, folder in remapped.items() if not self.webman.unmap(folder + name)]
        if failed:
            sys.exit('webMAN did not confirm that these remaps are gone: ' + ', '.join(failed)
                     + '. No file was deleted. Restart the PS3 and run this again.')
        print(f'{len(remapped)} remaps taken back')

        # The XMB is not reloaded: on a real console that ended in a black screen
        console = Console(self.host)
        unwanted = ours + (yours if delete_all else [])
        left = [path for path in unwanted if not console.delete_if_there(path)]
        for folder in folders + [TARGET]:
            try:
                console.remove_folder(folder)
            except ftplib.error_perm:
                pass  # not empty
        console.close()
        if os.path.exists(self.state_path):
            os.remove(self.state_path)

        print(f'{len(unwanted) - len(left)} files deleted.', *[f'Could not be deleted: {path}' for path in left], sep='\n')
        still_there = f' Your files are still in {TARGET}.' if yours and not delete_all else ''
        print(f'XMB Extensions is removed.{still_there} Apps keep their own xmb_ext.xml in their folder; it does nothing now.'
              '\n\nNow restart the PS3. Until then the XMB on the screen is still the changed one, without its files.')


def parse_options():
    has_console = os.path.isdir(ROOT + '/console/xmb_ext')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--remap', action='store_true', help='only remap and reload')
    parser.add_argument('--check', action='store_true', help='only show what would be done')
    parser.add_argument('--remove', action='store_true', help='take XMB Extensions off the PS3')
    parser.add_argument('--all', action='store_true', help='with --remove: also your own files')
    parser.add_argument('--keep', action='store_true', help='with --remove: keep your own files, do not ask')
    parser.add_argument('--no-reload', action='store_true',
                        help="do not use webMAN's reload; start any game and quit it to load the files")
    parser.add_argument('--wait', action='store_true',
                        help='wait until the PS3 is reachable (start it right after switching the console on)')
    parser.add_argument('--host', default=os.environ.get('PS3_HOST'),
                        help='address of the PS3 (or PS3_HOST=ADDRESS; the last one is remembered in DIR/host.txt)')
    parser.add_argument('--dir', default=ROOT + ('/console' if has_console else '/out'),
                        help='folder with xmb_ext and build.json (default: console/ if there is one, else out/)')
    return parser.parse_args()


def wait_for_xmb(webman, keep_trying):
    while True:
        try:
            if webman.shows_xmb():
                return
            sys.exit('A game or app seems to be running. Go back to the XMB first. Stopped.')
        except OSError as error:
            if not keep_trying:
                sys.exit(f'No answer from webMAN at {webman.host} ({error}). Is the PS3 on? --wait keeps trying.')
            time.sleep(3)


def main():
    options = parse_options()
    folder = os.path.abspath(options.dir)
    host = options.host
    if not host and os.path.exists(folder + '/host.txt'):
        with open(folder + '/host.txt') as f:
            host = f.read().strip()
    if not host:
        sys.exit('Which PS3? Give its address: --host 192.168.1.20')
    if not os.path.exists(folder + '/build.json'):
        sys.exit(f'{folder} has no build.json: nothing was built there, or the build stopped half-way. Run install.py.')

    deployment = Deployment(folder, host)
    wait_for_xmb(deployment.webman, options.wait)
    try:
        if options.remove:
            deployment.remove(options.check, options.all, options.keep)
        else:
            deployment.install(options.check, options.remap, not options.no_reload)
    except (OSError, EOFError, ftplib.Error) as error:
        sys.exit(f'The PS3 stopped answering ({error}). Run this again.')


if __name__ == '__main__':
    main()
