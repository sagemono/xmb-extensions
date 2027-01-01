#!/usr/bin/env python3
"""Evilnat's Custom Firmware Tools as a menu without folders inside folders.

usage: slim_menu.py category_network.xml OUTDIR
       slim_menu.py --wrench XMB_EXT_FOLDER FILE.xml...     only gives the settings in finished files their wrench

Writes OUTDIR/cfw_tools.xml (its first view: seg_settings_menu), OUTDIR/select/cfw_*.txt and OUTDIR/cfw/*.xml.

- A folder with a plain list of values becomes one entry with a list of choices (select/cfw_*.txt).
- A line that switches something over becomes an Off/On entry that shows how it is now.
- A folder that only asks for confirmation becomes the line itself with "confirm" (Sony's Yes/No screen).
- Small folders are opened up into the list they were in.
- Every other folder gets a small file of its own with unchanged content, because the in-game XMB shows nothing at all from
  a file as big as the firmware's (180 KB).
"""
import os
import re
import sys

from patch_common import CONSOLE_FOLDER

ROOT_VIEW = 'seg_settings_menu'
ADDRESS = 'xmb://localhost' + CONSOLE_FOLDER + 'cfw/'
XML_START = '<?xml version="1.0" encoding="UTF-8"?>\n'
MAX_CHOICES = 40      # these three: limits of src/flash.h
MAX_FILE = 3072
MAX_ACTION = 64

MODULE_ACTION = 'type:x-xmb/module-action'
LIST_OF_CHOICES = 'type:x-xmb/xmliboard'
DOWNLOAD = 'type:x-xmb/xmlnpsignup'

# ---- what is known about the firmware's menu (Evilnat 4.93) ----

# Folders with a list of values: the action on which the list starts, None = the first
LISTS = {
    'seg_overclock_custom': 'oc_default',
    'seg_overclock_core': 'oc_core_500',
    'seg_overclock_memory': 'oc_memory_650',
    'seg_dynamic_fan_settings': None,
    'seg_manual_fan_settings': None,
    'seg_manual_ps2_fan_settings': 'fan_ps2mode_syscon',
    'seg_dynamic_ps2_fan_settings': None,
    'seg_xreg_region': 'set_region_default',
    'seg_led_settings': None,
}

# Where such a list reads what is set now (docs/REGISTER_YOUR_APP.md), and the value that each action stores, as xai_plugin
# gives it to its own functions. The others (LEDs, clocks) cannot be read
REGIONS = ('japan', 'usa', 'eur', 'korea', 'uk', 'mexico', 'australia', 'asia', 'taiwan', 'russia', 'china', 'hongkong',
           'brazil')
FAN_SPEEDS = {40: 102, 45: 117, 50: 128, 55: 142, 60: 154, 65: 168, 70: 180, 75: 192, 80: 206, 85: 218, 90: 232, 95: 244}
PS2_FAN_SPEEDS = {30: 79, 35: 91, 40: 102, 50: 128, 60: 154, 70: 180, 80: 206}
LIST_STATE = {
    'seg_xreg_region': ('reg:1d', {
        'set_region_default': 0,
        **{f'set_region_{name}': 131 + i for i, name in enumerate(REGIONS)}}),
    'seg_dynamic_fan_settings': ('cobra:15', {
        'fan_mode_60': 2, 'fan_mode_65': 3, 'fan_mode_70': 4, 'fan_mode_75': 5}),
    'seg_manual_fan_settings': ('cobra:15', {
        f'fan_manual_{percent}': value for percent, value in FAN_SPEEDS.items()}),
    'seg_manual_ps2_fan_settings': ('cobra:16', {
        'fan_ps2mode_syscon': 1,
        **{f'fan_ps2mode_{percent}': value for percent, value in PS2_FAN_SPEEDS.items()}}),
}

# A folder that holds only lists: they move up, with names that still say what they are
ONLY_LISTS = {
    'seg_fan_ps2_settings': {
        'seg_manual_ps2_fan_settings': 'PS2 Mode - Manual',
        'seg_dynamic_ps2_fan_settings': 'PS2 Mode - Dynamic',
    },
}

# What may run while a game is running (ingame = enable, see src/flash.c): clocks, fan, LEDs and lines that only show
# something. All others first ask to quit the game
INGAME_LISTS = set(LISTS) - {'seg_xreg_region'}
INGAME_ACTIONS = {
    'show_clocks', 'oc_default', 'fan_data', 'fan_mode_disabled', 'fan_mode_syscon', 'fan_mode_max', 'ps3_lifetime',
    'show_ids', 'show_bd_info', 'check_region_values', 'check_targetid', 'cobra_info', 'check_qa', 'show_accountid',
    'check_ros_bank', 'check_8th_spe', 'show_version',
}

# Lines that only tell something: their message goes into Sony's text window, which stays, instead of a notification
# (plugged() in src/flash.c)
TELLING_ACTIONS = INGAME_ACTIONS - {
    'oc_default', 'fan_mode_disabled', 'fan_mode_syscon', 'fan_mode_max', 'show_version',
} | {'cex2dex_showinfo', 'applicable_version'}

# Lines that switch something over without saying how it is now.
# action: (where the state comes from = first line of the file in select/, name or None for the firmware's, choices)
OFF_ON = ('msg_off', 'msg_on')
CEX_DEX = ('CEX', 'DEX')
SWITCHES = {
    # a file is there
    'toggle_npsignin_lck': ('?/dev_flash/vsh/resource/npsignin_plugin.lck', 'PSN Protection', OFF_ON),
    'toggle_plugins': ('?/dev_hdd0/boot_plugins.txt', 'Cobra Plugins', OFF_ON),
    'toggle_xmb_waves': ('?/dev_flash/vsh/resource/qgl/lines.qrc.ori', 'FW 2.70 XMB Waves', OFF_ON),
    'toggle_bt_audio': ('?/dev_flash/sys/external/libaudio.sprx.ori', 'Third Party BT Headset', OFF_ON),
    'toggle_devblind': ('?/dev_blind', 'Mount dev_blind', OFF_ON),
    'toggle_sysconf': ('?/dev_flash/vsh/module/sysconf_plugin.sprx.cex', 'Debug Settings', CEX_DEX),
    'toggle_vsh': ('?/dev_flash/vsh/module/vsh.self.cex', 'XMB Mode', CEX_DEX),
    'toggle_external_cobra': ('?/dev_flash/sys/usb_flag', 'External Cobra', OFF_ON),
    'swap_ip_xmb': ('?/dev_flash/vsh/module/xmb_plugin.sprx.cex', 'Host Information on XMB', OFF_ON),
    'toggle_coldboot': ('?/dev_flash/vsh/resource/coldboot.raf.ori', 'Coldboot', ('Original', 'Custom')),
    'cobra_version': ('?/dev_flash/sys/stage2.cex.debug', 'Cobra Version', ('Debug', 'Release')),
    'cobra_mode': ('?!/dev_flash/sys/stage2.cex.bak', 'Cobra', OFF_ON),
    # Cobra's settings
    'toggle_ofw_mode': ('?cobra:17', 'OFW Mode on Boot', (
        ('msg_off', 'cobra:17=0'), ('msg_on', 'cobra:17=1'), ('Partial', 'cobra:17=2'))),
    'toggle_gameboot': ('?cobra:18', 'Gameboot', OFF_ON),
    'toggle_epilepsy_warning': ('?cobra:19', 'Epilepsy Warning', OFF_ON),
    'toggle_coldboot_animation': ('?!cobra:20', 'Coldboot Animation', OFF_ON),
    'toggle_hidden_trophy_patch': ('?cobra:21', 'Show Hidden Trophies', OFF_ON),
    'toggle_demo': ('?!cobra:22', 'Demo Unlocker', OFF_ON),
    # the console's settings
    'toggle_dlna': ('?set:d0261d72:14:0:1:72', 'DLNA', OFF_ON),
    'toggle_dvdtvsys': ('?set:16a8a805:9c:0:2', None, ('NTSC', 'PAL')),
    'button_assignment': ('?set:0af1f161:10:0:1', None, ('\uf880 Enter / \uf881 Back', '\uf881 Enter / \uf880 Back')),
    # a plugin is loaded
    'toggle_trophy_unlocker': ('?plu:pluginLoader', 'Trophy Unlocker', OFF_ON),
    'toggle_trophy_unlocker_lite': ('?plu:pluginLoader', 'Trophy Unlocker LITE', OFF_ON),
    # EEPROM. Not recovery_mode: switching it on restarts the console at once, so it is never seen on
    'toggle_8th_spe': ('?eep:48c30:06:07', '8th SPE', OFF_ON),
    'service_mode': ('?eep:48c07:ff:00', 'Factory Service Mode', OFF_ON),
    # a word of the kernel
    'swap_kernel': ('?lv2:3004:0034fbb0:003759c0', 'Kernel', CEX_DEX),
}

# Rebug tools: a word of the hypervisor's own code. Addresses, values and page positions come from lv1.self of the D-PEX
# 4.93 firmware file (its code is identical to a dump of the console), never from a search on a running console.
# action: (address, word when off, word when on)
LV1_WORDS = {
    'rbt_pp': (0x309e4c, 0x6400ffff, 0xe8830018),
    'rbt_lv2': (0x2b4434, 0x419e0118, 0x60000000),
    'rbt_htab': (0x2dd70c, 0x41da0054, 0x60000000),
    'rbt_enc': (0x274fec, 0x392001cf, 0x392001df),
    'rbt_lpar': (0x2e4e28, 0xe81e0018, 0xe81e0020),
    'rbt_spe': (0x2f9eb8, 0x39200009, 0x3920ffff),
    'rbt_dabr': (0x2eb550, 0x3800000b, 0x3800000f),
    'rbt_gart': (0x214f1c, 0x3c000001, 0x38001000),
    'rbt_acl': (0x25c504, 0x5463063e, 0x38600001),
}
# LV1 loads its modules page by page to addresses only it knows, so the word is looked for at one place of each page, inside
# the ranges that xai_plugin itself reads. action: (two words to find it by, distance, word when off, on; place in the page;
# ranges of pages)
LV1_PAGES = {
    'rbt_indi': ('3860000d:3800000d:8:7c630038:38600000', 0x58c, ((0xac, 0xff), (0x1b0, 0x1bf))),
    'rbt_um': ('7fc3f378:4802d40d:8:e8180008:38000000', 0xbcc, ((0xfa, 0xfe), (0x700, 0x70f))),
    'rbt_pkg': ('fbc10070:480301d1:1c:419d00a8:60000000', 0xe08, ((0xf0, 0x11f), (0x700, 0x7ff))),
    'rbt_keys': ('2ba90003:38000009:8:419d004c:60000000', 0xd48, ((0x710, 0x71f),)),
    'rbt_dm': ('48004ec5:e8170008:10:f8010098:60000000', 0xa54, ((0x150, 0x17f),)),
    'rbt_smgo': ('39200003:f91f0068:8:640003fb:6400ffff', 0x4c4,
                 ((0x115, 0x11f), (0x150, 0x15f), (0x375, 0x37f), (0x780, 0x781))),
    'rbt_go': ('386000ff:4800dcf1:8:38600000:38600001', 0x088, ((0x110, 0x11f), (0x160, 0x16f), (0x1b0, 0x1bf))),
}
for _action, (_address, _off, _on) in LV1_WORDS.items():
    SWITCHES[_action] = (f'?lv1:{_address:x}:{_off:08x}:{_on:08x}', None, OFF_ON)
for _action, (_words, _place, _pages) in LV1_PAGES.items():
    _ranges = ':'.join(f'{(first << 12) + _place:x}:{(last << 12) + _place:x}' for first, last in _pages)
    SWITCHES[_action] = (f'?lv1p:{_words}:{_ranges}', None, OFF_ON)

# Actions for hardware that not every console has (src/needs.c). xai_plugin refuses these with NAND memory (0x101734c)
NEEDS = {
    'recovery_mode': 'nor',
    'enable_decr_support': 'nor',
    'disable_decr_support': 'nor',
}

# Folders that are opened up: their lines go into the list the folder was in
OPENED = {'seg_xreg_settings', 'seg_trophy_unlocker', 'seg_filemanager_flash', 'seg_filemanager_optical',
          'seg_filemanager_usb', 'seg_filemanager_memorycard'}
# A folder with too many lines for that: it moves up, next to the folder it was in
MOVED_UP = {'seg_fsm_tools': 'seg_recovery_menu'}
DOWNLOADS = 'seg_optional_updates'  # each of its folders holds one download


# ---- reading XML as text, so that what we do not change stays as it is ----

def find_views(text):
    """{name: the whole <View>}"""
    return {match[1]: match[0] for match in re.finditer(r'<View id="([^"]+)">.*?</View>', text, re.S)}


def find_lines(view):
    """the <Query> and <Item> elements"""
    return re.findall(r'<(?:Query|Item)\s.*?/>', view, re.S)


def attribute(element, name):
    match = re.search(r'\b%s\s*=\s*"([^"]*)"' % name, element)
    return match[1] if match else None


def attributes(element):
    return dict(re.findall(r'([\w-]+)\s*=\s*"([^"]*)"', element))


def linked_view(line):
    """the view of the same file that a line opens, or None"""
    source = attribute(line, 'src')
    return source[1:] if source and source.startswith('#') else None


def find_table(view, line):
    """the <Table> with the line's name, icon and so on"""
    match = re.search(r'<Table key="%s">.*?</Table>' % re.escape(attribute(line, 'attr') or ' '), view, re.S)
    return match and match[0]


def find_pairs(table):
    return re.findall(r'<Pair key="([^"]+)"><String>(.*?)</String>', table, re.S)


def action_of(table):
    return dict(find_pairs(table)).get('module_action')


def pair(key, value):
    return f'<Pair key="{key}"><String>{value}</String></Pair>'


def add_pairs(table, pairs):
    lines = ''.join(f'\n\t\t\t\t{pair(key, value)}' for key, value in pairs)
    return re.sub(r'\s*</Table>$', lambda _: lines + '\n\t\t\t</Table>', table)


def change_tables(change, text):
    return re.sub(r'<Table key=.*?</Table>', lambda match: change(match[0]), text, flags=re.S)


def change_views(change, text):
    return re.sub(r'<View id=.*?</View>', lambda match: change(match[0]), text, flags=re.S)


def read(path):
    with open(path, encoding='utf8') as f:
        return f.read()


def write(path, text):
    with open(path, 'w', encoding='utf8', newline='\n') as f:
        f.write(text)


# ---- step 1: folders that are only a question, or only a few lines ----

class Flattener:
    def __init__(self, text):
        self.text = text
        self.views = find_views(text)
        self.questions = set()
        self.downloads = {linked_view(line) for line in find_lines(self.views[DOWNLOADS])}
        self.opened = OPENED | self.downloads

    def run(self):
        """returns the whole text with fewer folders"""
        for folder, neighbour in MOVED_UP.items():
            self.move_up(folder, neighbour)
        for name in self.views:
            if name in OPENED:
                continue
            for line in find_lines(self.views[name]):
                target = linked_view(line)
                if target not in self.views:
                    continue
                if target.startswith('seg_confirm_'):
                    self.make_question(name, line, target)
                elif target in self.opened:
                    self.open_up(name, line, target)
        print(len(self.questions), 'confirmation folders are questions now;', len(self.opened), 'folders opened up')
        gone = self.questions | self.opened
        return re.sub(r'<View id="([^"]+)">.*?</View>',
                      lambda match: '' if match[1] in gone else self.views[match[1]], self.text, flags=re.S)

    def names_in(self, view):
        return {attribute(line, name) for line in find_lines(self.views[view]) for name in ('attr', 'key')}

    def content(self, view, seen=()):
        """[(view, line)] that a folder shows. A folder that holds only one folder without a title counts as that one"""
        lines = find_lines(self.views[view])
        if len(lines) == 1:
            inner = linked_view(lines[0])
            table = find_table(self.views[view], lines[0]) or ''
            if inner in self.views and inner not in seen and 'key="title' not in table:
                return self.content(inner, seen + (view,))
        return [(view, line) for line in lines]

    def move_up(self, folder, neighbour):
        """from the view `neighbour` into the first view, below `neighbour`"""
        line, = [line for line in find_lines(self.views[neighbour]) if linked_view(line) == folder]
        above, = [line for line in find_lines(self.views[ROOT_VIEW]) if linked_view(line) == neighbour]
        table = find_table(self.views[neighbour], line)
        assert attribute(line, 'attr') not in self.names_in(ROOT_VIEW)
        self.views[neighbour] = self.views[neighbour].replace(line, '').replace(table, '')
        root = self.views[ROOT_VIEW].replace(above, above + '\n\t\t\t' + line)
        self.views[ROOT_VIEW] = root.replace('</Attributes>', table + '\n\t\t</Attributes>', 1)

    def make_question(self, name, line, target):
        """title, icon and description of the folder, action and question of the line in it"""
        (inner_view, inner_line), = self.content(target)
        inner = dict(find_pairs(find_table(self.views[inner_view], inner_line)))
        assert inner['module_action'] and attribute(inner_line, 'class') == MODULE_ACTION

        table = find_table(self.views[name], line)
        new_table = re.sub(r'\s*<Pair key="(?:child|str_noitem)">.*?</Pair>', '', table, flags=re.S)
        assert not re.search('key="(?:module_|bar_|confirm)', new_table)
        new_table = add_pairs(new_table, [(key, inner[key]) for key in ('module_name', 'module_action', 'bar_action')]
                              + [('confirm', inner.get('info_rsc') or inner['info'])])
        key, attr = attribute(line, 'key'), attribute(line, 'attr')
        new_line = f'<Item class="{MODULE_ACTION}" key="{key}" attr="{attr}" />'
        self.views[name] = self.views[name].replace(table, new_table).replace(line, new_line)
        self.questions.add(target)

    def open_up(self, name, line, target):
        """the folder's lines and their tables take the place of the folder's own"""
        folder_table = find_table(self.views[name], line)
        used = self.names_in(name) - {attribute(line, 'attr'), attribute(line, 'key')}
        lines, tables = [], []
        for inner_view, inner_line in self.content(target):
            table = find_table(self.views[inner_view], inner_line)
            if attribute(inner_line, 'class') == DOWNLOAD:  # is called "Install" in its folder: gets the folder's name
                title = re.search(r'key="title(?:_rsc)?"><String>(.*?)<', folder_table)[1]
                table, count = re.subn(r'(key="content_name"><String>)msg_install<',
                                       lambda match: match[1] + title + '<', table)
                assert count == 1
            its_names = {attribute(inner_line, 'attr'), attribute(inner_line, 'key')}
            assert not its_names & used, (name, inner_line)
            used |= its_names
            lines.append(inner_line)
            tables.append(table)
        view = self.views[name].replace(folder_table, '\n\t\t\t'.join(tables))
        self.views[name] = view.replace(line, '\n\t\t\t'.join(lines))


# ---- step 2: lines that change ----

def add_needs(text):
    """lines for hardware that not every console has"""
    for action, needed in NEEDS.items():
        key, = [key for key, table in re.findall(r'<Table key="([^"]+)">(.*?)</Table>', text, re.S)
                if action_of(table) == action]
        text, count = re.subn(r'(<Item\s[^>]*?attr\s*=\s*"%s")' % re.escape(key), rf'\1 needs="{needed}"', text)
        assert count == 1, (action, count)
    return text


def add_switches(text, out):
    """the lines in SWITCHES become entries with a list of two or three choices, which shows the state"""
    done = set()

    def change_view(view):
        keys = []

        def change_table(table):
            action = action_of(table)
            if action not in SWITCHES:
                return table
            state, name, choices = SWITCHES[action]
            assert len(action) < MAX_ACTION - 1
            keys.append(re.match(r'<Table key="([^"]+)"', table)[1])
            done.add(action)
            rows = [choice if isinstance(choice, tuple) else (choice, action) for choice in choices]
            write(f'{out}/select/cfw_{action}.txt', state + '\n' + ''.join('|'.join(row) + '\n' for row in rows))

            replaced = 'module_action|ingame' + ('|title|title_rsc' if name else '')
            table = re.sub(r'\s*<Pair key="(?:%s)"><String>.*?</String></Pair>' % replaced, '', table)
            title = [('title', name)] if name else []
            return add_pairs(table, title + [('fs_path', f'{CONSOLE_FOLDER}select/cfw_{action}.txt'),
                                             ('ingame', 'disable')])

        view = change_tables(change_table, view)
        for key in keys:
            pattern = r'(<Item\s+class\s*=\s*")%s("[^>]*?attr\s*=\s*"%s")' % (MODULE_ACTION, re.escape(key))
            view, count = re.subn(pattern, rf'\1{LIST_OF_CHOICES}\2', view)
            assert count == 1, (key, count)
        return view

    text = change_views(change_view, text)
    assert done == set(SWITCHES), set(SWITCHES) - done
    return text


def mark_actions(table):
    """what may run in a game, and what shows its message in a window"""
    action = action_of(table)
    for key, value, actions in (('ingame', 'enable', INGAME_ACTIONS), ('result', 'window', TELLING_ACTIONS)):
        if action in actions and f'key="{key}"' not in table:
            table = table.replace('</Table>', f'\t{pair(key, value)}\n\t\t\t</Table>')
    return table


# ---- step 3: the new files ----

class Menu:
    """writes the new menu from the changed text"""

    def __init__(self, text, out):
        self.out = out
        # {view: ({table: [(key, value)]}, [(Query or Item, its attributes)])}
        self.parsed = {}
        for name, view in re.findall(r'<View id="([^"]+)">(.*?)</View>', text, re.S):
            tables = {key: find_pairs(table)
                      for key, table in re.findall(r'<Table key="([^"]+)">(.*?)</Table>', view, re.S)}
            lines = [(tag, attributes(line)) for tag, line in re.findall(r'<(Query|Item)\s(.*?)/>', view, re.S)]
            self.parsed[name] = (tables, lines)
        self.views = {name: change_tables(mark_actions, view) for name, view in find_views(text).items()}
        self.files = {}  # folder: content of its own file
        self.lists = []  # (folder, number of choices)

    def run(self):
        text = [XML_START.strip(), "<!-- Made by tools/slim_menu.py from the firmware's category_network.xml -->",
                '<XMBML version="1.0">']
        waiting, done = [ROOT_VIEW], set()
        while waiting:
            name = waiting.pop(0)
            if name not in done:
                done.add(name)
                text += self.write_view(name, waiting)
        text += ['</XMBML>', '']
        assert {folder for folder, _ in self.lists} == set(LISTS)

        write(self.out + '/cfw_tools.xml', add_wrenches('\n'.join(text), self.out))
        for folder, content in self.files.items():
            write(f'{self.out}/cfw/{self.short(folder)}.xml', add_wrenches(content, self.out))
        print(len(self.files), 'folders in own files, largest',
              max(len(content.encode()) for content in self.files.values()), 'bytes;', len(done), 'views copied;',
              ', '.join(f'{self.short(folder)} {count}' for folder, count in self.lists))

    @staticmethod
    def short(folder):
        return folder.removeprefix('seg_')

    def leads_to_list(self, name, seen=()):
        if name not in self.parsed or name in seen:
            return False
        targets = [line['src'][1:] for _, line in self.parsed[name][1] if line.get('src', '').startswith('#')]
        return any(target in LISTS or self.leads_to_list(target, seen + (name,)) for target in targets)

    def write_view(self, name, waiting):
        """returns its lines of text; views that it leads to go to `waiting` or into files of their own"""
        tables, lines = [], []  # [(key, pairs)], [text]

        def add(source, tag, line, title=None):
            """title: a new one"""
            line = dict(line)
            pairs = list(source.get(line.get('attr'), []))
            action, has_ingame = dict(pairs).get('module_action'), 'ingame' in dict(pairs)
            if action in INGAME_ACTIONS and not has_ingame:
                pairs.append(('ingame', 'enable'))
            if action in TELLING_ACTIONS:
                pairs.append(('result', 'window'))

            target = line.get('src', '')
            target = target[1:] if target.startswith('#') else None
            if target in ONLY_LISTS:
                inner_tables, inner_lines = self.parsed[target]
                for inner_tag, inner_line in inner_lines:
                    add(inner_tables, inner_tag, inner_line, ONLY_LISTS[target][inner_line['src'][1:]])
                return
            if target in LISTS:
                unwanted = {'child', 'info', 'info_rsc'} | ({'title', 'title_rsc'} if title else set())
                pairs = [(key, value) for key, value in pairs if key not in unwanted]
                pairs += ([('title', title)] if title else []) + self.write_list(target, LISTS[target])
                tag, line = 'Item', {'class': LIST_OF_CHOICES, 'key': line['key'], 'attr': line['attr']}
            elif target and self.leads_to_list(target):
                waiting.append(target)
            elif target:
                line['src'] = self.write_folder(target)
            if line.get('attr'):
                tables.append((line['attr'], pairs))
            lines.append(f'\t\t\t<{tag} ' + ' '.join(f'{key}="{value}"' for key, value in line.items()) + ' />')

        source, source_lines = self.parsed[name]
        for tag, line in source_lines:
            add(source, tag, line)
        assert len({key for key, _ in tables}) == len(tables), name

        text = [f'\t<View id="{name}">', '\t\t<Attributes>']
        for key, pairs in tables:
            text.append(f'\t\t\t<Table key="{key}">')
            text += [f'\t\t\t\t{pair(its_key, value)}' for its_key, value in pairs]
            text.append('\t\t\t</Table>')
        return text + ['\t\t</Attributes>', '\t\t<Items>'] + lines + ['\t\t</Items>', '\t</View>']

    def write_folder(self, folder):
        """this view and all it leads to, as they are, in a file of their own; returns its address"""
        names, waiting = [], [folder]
        while waiting:
            name = waiting.pop(0)
            if name not in names and name in self.views:
                names.append(name)
                waiting += re.findall(r'src\s*=\s*"#([^"]+)"', self.views[name])
        assert names, folder
        views = '\n\t'.join(self.views[name] for name in names)
        self.files[folder] = f'{XML_START}<XMBML version="1.0">\n\t{views}\n</XMBML>\n'
        return f'{ADDRESS}{self.short(folder)}.xml#{folder}'

    def write_list(self, folder, start):
        """the file with the choices; returns the pairs of the entry that shows it"""
        tables, lines = self.parsed[folder]
        rows, infos, modules = [], set(), set()
        for tag, line in lines:
            values = dict(tables[line['attr']])
            assert tag == 'Item' and line['class'] == MODULE_ACTION and values.get('bar_action') == 'none', (folder, line)
            name = values.get('title_rsc') or values['title']
            assert '|' not in name and '\n' not in name and len(values['module_action']) < MAX_ACTION
            rows.append((name, values['module_action']))
            infos.add(values.get('info_rsc'))
            modules.add(values['module_name'])
        assert len(modules) == 1 and 0 < len(rows) <= MAX_CHOICES

        if folder in LIST_STATE:
            source, value_of = LIST_STATE[folder]
            first_line = f'?{source}=' + ','.join(str(value_of[action]) for _, action in rows)
        else:
            first_line = f'-{[action for _, action in rows].index(start) if start else 0}'
        text = first_line + '\n' + ''.join(f'{name}|{action}\n' for name, action in rows)
        assert len(text.encode()) < MAX_FILE
        file = f'select/cfw_{self.short(folder)}.txt'
        write(f'{self.out}/{file}', text)
        self.lists.append((folder, len(rows)))

        pairs = [('fs_path', CONSOLE_FOLDER + file), ('module_name', modules.pop()),
                 ('ingame', 'enable' if folder in INGAME_LISTS else 'disable')]
        if len(infos) == 1 and None not in infos:
            pairs.append(('info_rsc', infos.pop()))
        return pairs


# ---- step 4: wrenches ----

def add_wrenches(text, out):
    """As in Sony's Settings, a line that shows a value, and a text of the settings file, has the wrench: the theme's 3D icon
    (icon_notation, see ICON_NOTATIONS in patch_lines.py; icon_rsc is for the in-game XMB). Lists that only start something
    (first line "-N") keep their icon"""
    def only_starts(file):
        return read(f'{out}/select/{file}').startswith('-')

    def add_wrench(table):
        file = re.search(r'<Pair key="fs_path"><String>%s((select/)|input/=)([^<]*)' % CONSOLE_FOLDER, table)
        if not file or 'icon_notation' in table or file[2] and only_starts(file[3]):
            return table
        return re.sub(r'(\s*)<Pair key="icon_rsc"><String>[^<]*</String></Pair>',
                      r'\1' + pair('icon_rsc', 'tex_sett') + r'\1' + pair('icon_notation', 'WNT_XmbItemSetting'),
                      table, count=1)

    def fit_layout(table):
        """the other lines of such a page: their own icon, but size and place as next to a wrench"""
        if 'tex_sett<' in table or '"layout"' in table:
            return table
        return re.sub(r'(\s*)(<Pair key="icon_rsc"><String>[^<]*</String></Pair>)',
                      r'\1\2\1' + pair('layout', 'settings'), table, count=1)

    def change(view):
        if '<Query' in view:  # not on a page with folders: Sony's folders have no such size
            return view
        view = change_tables(add_wrench, view)
        return change_tables(fit_layout, view) if 'tex_sett<' in view else view

    return change_views(change, text)


def slim(source, out):
    text = re.sub(r'<!--.*?-->', '', read(source), flags=re.S)
    # Evilnat calls it "Toggle Recovery Mode"
    text = text.replace(pair('title_rsc', 'msg_recovery_mode_title'), pair('title', 'Recovery Mode'))
    for folder in ('select', 'cfw'):
        os.makedirs(f'{out}/{folder}', exist_ok=True)
    text = Flattener(text).run()
    text = add_switches(add_needs(text), out)
    Menu(text, out).run()


def main():
    if sys.argv[1] == '--wrench':
        folder, files = sys.argv[2], sys.argv[3:]
        for path in files:
            write(path, add_wrenches(read(path), folder))
    else:
        slim(*sys.argv[1:3])


if __name__ == '__main__':
    main()
