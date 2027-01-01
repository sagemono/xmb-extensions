#!/usr/bin/env python3
"""Builds XMB Extensions for your PS3 from its own firmware files, and puts it on the console.

  python3 install.py 192.168.1.20                your PS3's address: reads the files it needs from the console, builds,
                                                 copies the result over, loads it
  python3 install.py 192.168.1.20 --build-only   the same without changing anything on the console
  python3 install.py PS3UPDAT.PUP                builds from a firmware file (then: tools/deploy.py --host ADDRESS)
  python3 install.py FOLDER                      builds from a copy of dev_flash

The console needs webMAN MOD (its FTP and web server) and has to show the XMB, not a game.
Nothing in /dev_flash is changed: the patched files go to /dev_hdd0/vsh/xmb_ext and webMAN shows them to the XMB in place of
the originals. A restart of the PS3 brings back the normal XMB.
The result is in out/xmb_ext (--out). Needs Python 3.10 or newer, Pillow 11.2 or newer, and scetool with its keys (see
README.md).
"""
import argparse
import ftplib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = ROOT + '/tools'
sys.path.insert(0, TOOLS)

import cfw_extract  # noqa: E402
import rco_icons    # noqa: E402
import sce          # noqa: E402
from ps3ftp import Link  # noqa: E402

CONSOLE_FOLDER = '/dev_hdd0/vsh/xmb_ext/'

# ---- what is read from the firmware. Paths in dev_flash ----

MODULES = ['xmb_plugin', 'explore_plugin', 'kensaku_plugin', 'xmb_ingame', 'explore_category_network']
LAYOUTS = ['xmb_plugin_normal', 'xmb_ingame', 'explore_category_network', 'explore_category_game',
           'explore_category_sysconf', 'explore_plugin_full']
MENUS = 'vsh/resource/explore/xmb/'
NETWORK_MENU = MENUS + 'category_network.xml'
REPLACED = [f'vsh/module/{name}.sprx' for name in MODULES] + [f'vsh/resource/{name}.rco' for name in LAYOUTS]
NEEDED = REPLACED + [NETWORK_MENU]
XAI_MODULE, XAI_LAYOUT = 'vsh/module/xai_plugin.sprx', 'vsh/resource/xai_plugin.rco'
OPTIONAL = [XAI_MODULE, XAI_LAYOUT]

# ---- the firmwares this was made for, all 4.93: start of the SHA-256 of decrypted modules ----

FIRMWARES = {  # (xmb_plugin, explore_plugin)
    ('553b3e212cb4b343', '80b08ea439bf4fdb'): '4.93 (Sony)',
    ('553b3e212cb4b343', '5a0124adb06b2bd1'): '4.93 CEX (Evilnat)',
    ('553b3e212cb4b343', '58dcfbe9f94e272b'): '4.93 PEX (Evilnat)',
    ('0ee514b7abccf9dd', '58dcfbe9f94e272b'): '4.93 D-PEX (Evilnat)',
}
SAME_IN_ALL = {
    'kensaku_plugin': 'c8a17b229f916177',
    'explore_category_network': '45e6d902029fb96b',
}
# Evilnat 4.93: what tools/slim_menu.py and rco_level.py know about it
KNOWN_XAI_MODULE = '6f4375be'
KNOWN_XAI_LAYOUT = 'da9043e3'
CFW_MENU = b'seg_cfw_settings'

# the Information Board, see tools/patch_lines.py: page, x, y, width, height, folder, address
BOARD = (f'page_xmb_indicator,607,-14,451,676,{CONSOLE_FOLDER}infoboard/,{CONSOLE_FOLDER}infoboard/rss.swf'
         '?_widget_lang=en&_widget_region=uc2&_widget_country=us&_widget_tmp=0')


def stop(message):
    sys.exit('\n' + message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def is_wanted(path):
    return path in NEEDED or path in OPTIONAL or path.startswith(MENUS) and path.endswith('.xml')


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def write(path, data):
    with open(path, 'wb') as f:
        f.write(data)


def read_text(path):
    return read(path).decode('utf8')


def write_text(path, text):
    write(path, text.encode('utf8'))


# ---- the firmware's files: {path in dev_flash: content} ----

def files_from_console(host):
    try:
        console = Link(host)
        console.open()
    except (OSError, EOFError, ftplib.Error) as error:
        stop(f'No FTP connection to {host} ({error}). Is the PS3 on, with webMAN MOD running?')
    files = {}
    for path in NEEDED + OPTIONAL:
        try:
            files[path] = console.read('/dev_flash/' + path)
        except ftplib.error_perm:
            pass  # not there; identify() checks what has to be
    for name, _ in console.list('/dev_flash/' + MENUS.rstrip('/')):
        path = MENUS + name
        if is_wanted(path) and path not in files:
            files[path] = console.read('/dev_flash/' + path)
    console.close()
    return files


def files_from_pup(pup):
    def path_in_flash(path):
        return path.split('dev_flash/', 1)[-1]

    try:
        files, _, unread = cfw_extract.extract(pup, lambda path: is_wanted(path_in_flash(path)))
    except ValueError as error:
        stop(f'{pup}: {error}')
    if unread:
        print('Packages that could not be read:', *[f'{name}: {error}' for name, error in unread], sep='\n  ')
    return {path_in_flash(path): data for path, data in files.items()}


def files_from_folder(folder):
    flash = next((path for path in (folder, folder + '/dev_flash') if os.path.isdir(path + '/vsh/module')), None)
    if not flash:
        stop(f'{folder} is not a copy of dev_flash: it has no vsh/module')
    paths = NEEDED + OPTIONAL
    if os.path.isdir(f'{flash}/{MENUS}'):
        paths += [MENUS + name for name in os.listdir(f'{flash}/{MENUS}') if name.endswith('.xml')]
    return {path: read(f'{flash}/{path}') for path in paths if os.path.isfile(f'{flash}/{path}')}


def identify(files):
    """decrypts the modules; returns (name of the firmware, {module: content})"""
    missing = [path for path in NEEDED if path not in files]
    if missing:
        stop('These files were not found: ' + ', '.join(missing))
    modules = {}
    for name in MODULES:
        try:
            modules[name] = sce.decrypt(files[f'vsh/module/{name}.sprx'])
        except OSError as error:
            stop(f'{name}.sprx: {error}')
    hashes = {name: sha256(data)[:16] for name, data in modules.items()}
    firmware = FIRMWARES.get((hashes['xmb_plugin'], hashes['explore_plugin']))
    if not firmware or any(hashes[name] != known for name, known in SAME_IN_ALL.items()):
        stop('This firmware is not supported, nothing was built. Supported: ' + ', '.join(FIRMWARES.values())
             + '.\nAlso if one of these files was replaced in dev_flash by hand. To ask for support, send this list:\n'
             + '\n'.join(f'  {name} {value}' for name, value in hashes.items()))
    return firmware, modules


# ---- the menus ----

def network_menu(xml, without_cfw, with_board):
    """Top level of the Network column: the firmware's own list, without the folder Custom Firmware Tools if it is in our
    column, and with the Information Board"""
    xml = re.sub(r'<!--.*?-->', '', xml, flags=re.S)
    root = re.search(r'<View id="root">.*?</View>', xml, re.S)[0]
    its_attributes = re.search(r'<Attributes>.*?</Attributes>', root, re.S)
    lines = []
    for query in re.findall(r'<Query\s[^>]*?/>', root, re.S):
        line = dict(re.findall(r'([\w-]+)\s*=\s*"([^"]*)"', query))
        if without_cfw and line['src'] == '#seg_cfw_settings':
            continue
        if line['src'].startswith('#'):
            line['src'] = 'xmb://localhost/%flash/xmb/category_network.xml' + line['src']
        lines.append(line)
        if with_board and line['key'] == 'seg_browser':
            lines.append({'class': 'type:x-xmb/folder-pixmap', 'key': 'seg_information_board',
                          'src': '#seg_information_board'})
    if not lines:
        stop('category_network.xml has an unknown form')

    text = ['<?xml version="1.0" encoding="UTF-8"?>',
            "<!-- Top level of the Network column, made by install.py. The entries themselves come from the firmware's own "
            'category_network.xml. -->',
            '<XMBML version="1.0">',
            '\t<View id="root">']
    if its_attributes:
        text.append('\t\t' + its_attributes[0])
    text.append('\t\t<Items>')
    text += ['\t\t\t<Query ' + ' '.join(f'{name}="{value}"' for name, value in line.items()) + ' />' for line in lines]
    text += ['\t\t</Items>', '\t</View>']
    board = read_text(ROOT + '/menus/infoboard_view.xml') if with_board else ''
    return '\n'.join(text) + '\n' + board + '</XMBML>\n'


def keep_or_drop(text, mark, keep):
    """the menu has parts between <!--[MARK]--> and <!--[/MARK]-->"""
    if keep:
        return re.sub(rf'<!--\[/?{mark}\]-->\n', '', text)
    return re.sub(rf'<!--\[{mark}\]-->.*?<!--\[/{mark}\]-->\n', '', text, flags=re.S)


# ---- building ----

def run(purpose, script, *arguments):
    process = subprocess.run([sys.executable, f'{TOOLS}/{script}', *arguments], cwd=ROOT, capture_output=True, text=True)
    if process.returncode:
        stop(f'{purpose} failed:\n{(process.stdout + process.stderr).strip()[-1500:]}')


class Build:
    def __init__(self, files, firmware, modules, out):
        self.files = files
        self.firmware = firmware
        self.modules = modules
        self.out = out
        self.result = out + '/xmb_ext'
        self.work = out + '/work'
        self.is_dex = 'D-PEX' in firmware
        has_cfw_menu = CFW_MENU in files[NETWORK_MENU]
        self.has_known_cfw_menu = has_cfw_menu and self.is_known(XAI_MODULE, KNOWN_XAI_MODULE)
        self.has_unknown_cfw_menu = has_cfw_menu and not self.has_known_cfw_menu

    def is_known(self, path, known):
        return path in self.files and sha256(self.files[path]).startswith(known)

    def run(self, board, title):
        """board = folder of the Information Board or None, title = name of the column or None"""
        self.write_sources()
        self.write_menu()
        self.write_settings()
        self.write_cfw_tools()
        write_text(self.result + '/network.xml',
                   network_menu(self.files[NETWORK_MENU].decode('utf8'), self.has_known_cfw_menu, bool(board)))
        if board:
            shutil.copytree(board, self.result + '/infoboard', ignore=shutil.ignore_patterns('off'))
        else:
            os.makedirs(self.result + '/infoboard')
            write(self.result + '/infoboard/off', b'')
        self.build_modules(title)
        self.write_information()

    def write_sources(self):
        """what the scripts in tools/ work with"""
        for folder in (self.result, self.work):
            shutil.rmtree(folder, ignore_errors=True)
        for folder in ('src', 'explore/xmb'):
            os.makedirs(f'{self.work}/{folder}')
        shutil.copytree(ROOT + '/menus', self.result, ignore=shutil.ignore_patterns('infoboard_view.xml'))
        for name, data in self.modules.items():
            write(f'{self.work}/src/{name}.prx', data)
        for path, data in self.files.items():
            if path.endswith('.rco'):
                write(f'{self.work}/src/{os.path.basename(path)}', data)
            elif path.startswith(MENUS):
                write(f'{self.work}/explore/xmb/{os.path.basename(path)}', data)

    def write_menu(self):
        path = self.result + '/category_custom.xml'
        menu = read_text(path)
        menu = keep_or_drop(menu, 'CFW', self.has_known_cfw_menu)
        menu = keep_or_drop(menu, 'DEX', self.is_dex)
        menu = menu.replace('@VERSION@', read_text(ROOT + '/VERSION').strip()).replace('@FIRMWARE@', self.firmware)
        if 'tex_adv_settings' not in rco_icons.pictures(self.files['vsh/resource/explore_plugin_full.rco']):
            menu = menu.replace('tex_adv_settings', 'tex_album_icon')  # only custom firmware has that picture
        write_text(path, menu)

    def write_settings(self):
        """Sony shows a text in the corner only in DEX firmware. Elsewhere there is none until it is chosen"""
        path = self.result + '/settings.txt'
        settings = read_text(path)
        if self.is_dex:
            settings = settings.replace('\ncorner=', '\ncorner=Connected From: %from\\n')
        else:
            settings = re.sub(r'\ncorner=.*', '\ncorner=', settings)
            os.remove(self.result + '/select/disp_from.txt')
        write_text(path, settings)

    def write_cfw_tools(self):
        if self.has_unknown_cfw_menu:
            print('The Custom Firmware Tools are of an unknown version: they stay as they are, in the Network column.')
        if not self.has_known_cfw_menu:
            return
        run('Making the menu of the Custom Firmware Tools', 'slim_menu.py',
            self.work + '/explore/xmb/category_network.xml', self.result)
        if self.is_known(XAI_LAYOUT, KNOWN_XAI_LAYOUT):
            run('Repairing the texts of xai_plugin', 'rco_level.py', self.work + '/src/xai_plugin.rco',
                self.result + '/xai_plugin.rco', 'msg_cobra_is_disd=msg_cobra_is_disabled')

    def build_modules(self, title):
        source, normal, ingame = self.work + '/src', self.work + '/normal', self.work + '/ingame'
        title = ['--title', title] if title else []
        run('Building the XMB files', 'build_cfw.py', source, normal, '--board', BOARD,
            '--network', f'xmb://localhost{CONSOLE_FOLDER}network.xml#root', *title)
        run('Building the files for the XMB over a game', 'build_ingame.py', source, self.result, self.work + '/explore',
            ingame, *title)
        for folder in (normal, ingame):
            for name in os.listdir(folder):
                if not name.endswith('.prx'):
                    shutil.copy(f'{folder}/{name}', self.result)

    def write_information(self):
        """build.json is for tools/deploy.py, which compares the originals with those on the console"""
        version = read_text(ROOT + '/VERSION').strip()
        originals = {'/dev_flash/' + path: sha256(self.files[path]) for path in REPLACED}
        write_text(self.out + '/build.json',
                   json.dumps({'version': version, 'firmware': self.firmware, 'originals': originals}, indent=1))
        count = sum(len(names) for _, _, names in os.walk(self.result))
        print(f'XMB Extensions {version} built for {self.firmware}: {count} files in {self.result}')


# ---- start ----

def parse_options():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', help='address of the PS3, a PS3UPDAT.PUP or a copy of dev_flash')
    parser.add_argument('--build-only', action='store_true', help='do not copy anything to the console')
    parser.add_argument('--out', default=ROOT + '/out', help='where to build (default: out)')
    parser.add_argument('--infoboard', metavar='FOLDER',
                        help='bring back the Information Board: a folder with rss.swf and icon.png (see README.md)')
    parser.add_argument('--title', help='other name for the column (default: Homebrew)')
    return parser.parse_args()


def check_programs():
    try:
        from PIL import __version__ as version
    except ImportError:
        stop('Pillow is missing: pip install Pillow')
    if tuple(map(int, version.split('.')[:2])) < (11, 2):
        stop(f'Pillow {version} is too old, 11.2 or newer is needed: pip install -U Pillow')
    sce.find()


def prepare_output(out):
    """only ever clears folders it made itself. Without build.json tools/deploy.py uploads nothing, so a build that stopped
    half-way never gets to the console"""
    finished, unfinished = out + '/build.json', out + '/.building'
    for name in ('xmb_ext', 'work'):
        if os.path.isdir(f'{out}/{name}') and not os.path.isfile(finished) and not os.path.isfile(unfinished):
            stop(f'{out}/{name} exists and was not made by this script. Choose another folder with --out.')
    os.makedirs(out, exist_ok=True)
    write(unfinished, b'')
    if os.path.isfile(finished):
        os.remove(finished)


def main():
    options = parse_options()
    source, out, board = options.source, os.path.abspath(options.out), options.infoboard
    check_programs()
    if board and not all(os.path.isfile(f'{board}/{name}') for name in ('rss.swf', 'icon.png')):
        stop(f'{board} has no rss.swf or no icon.png')
    prepare_output(out)

    is_console = not os.path.exists(source)
    if is_console and (not re.fullmatch(r'[\w.:-]+', source) or source.lower().endswith('.pup')):
        stop(f'{source}: no such file')
    print('Reading the firmware files from', source)
    if is_console:
        files = files_from_console(source)
    elif os.path.isdir(source):
        files = files_from_folder(source)
    else:
        files = files_from_pup(source)
    firmware, modules = identify(files)
    print('Firmware:', firmware)
    Build(files, firmware, modules, out).run(board and os.path.abspath(board), options.title)
    os.remove(out + '/.building')

    if is_console and not options.build_only:
        deploy = subprocess.run([sys.executable, TOOLS + '/deploy.py', '--dir', out, '--host', source])
        sys.exit(deploy.returncode)


if __name__ == '__main__':
    main()
