"""Everything of ours that happens when a line of the XMB is shown or pressed (src/flash.c): lists of choices, text entries,
questions, result windows and the Information Board. For explore_plugin and for the in-game column."""
import struct

from patch_common import CONSOLE_FOLDER, AddedCode
from prx import ADDR16_LO, ADDR32
from prxedit import branch, branch_target, is_branch, is_call

LINE_ACTION = 0x108b2fc  # the action of lines with a module_action

# Widths of the characters 32 to 126 in SCE-PS3-RD-R-LATIN.TTF, 200 = the letter size
CHARACTER_WIDTHS = bytes.fromhex(
    '4550648a8ac891455050648a455d4550'
    '8a8a8a8a8a8a8a8a8a8a50508a8a8a8a'
    'b08d8e909b867e9c9b3e5a897ab89aa0'
    '8a9e8f887b9b89bc827b865050508a64'
    '50767e738078417e7e35386f35af7e7f'
    '7e804d6c487e6b9c676f6a5045508a')
TEXT_BUSY = (b'The last action of this plugin is still running, so this one was not started.\n\n'
             b'If this does not change, restart the system.')
TEXT_LATE = b'No answer yet. It will appear as a message when it arrives.'

# struct state of src/flash.h: the same fields in the same order, with their sizes in bytes
STATE_FIELDS = (
    # the Information Board
    ('vtable', 4), ('board', 4), ('added', 4), ('size', 8), ('base', 64), ('url', 196), ('widget_name', 16), ('view', 16),
    ('page', 32), ('pos', 16), ('dim', 16), ('open_slot', 4), ('key_handler', 4), ('focused', 4), ('old_focus', 4),
    ('mode', 4), ('word', 40), ('digit', 8), ('sony_keys', 4), ('keys', 376), ('since', 8), ('off', 4), ('player_up', 4),
    ('iface', 32), ('off_file', 48), ('text_use', 8), ('text_board', 24), ('text', 128), ('nav_handler', 4), ('sony_nav', 8),
    # lists of choices
    ('menu_var', 4), ('pick_desc', 4), ('count', 4), ('current', 4), ('menu', 320), ('pick', 320), ('actions', 160),
    ('kind', 4), ('a_fs_path', 8), ('action', 64), ('file', 3076),
    # text entries
    ('input_handler', 4), ('input_item', 4), ('a_title', 8), ('input_action', 16), ('input_param', 16), ('input_path', 128),
    ('input_title', 128), ('input_text', 1024), ('msg_edit', 16),
    ('queue', 4), ('ingame_plugin', 4), ('a_module_name', 12), ('a_ingame', 8),
    # questions and windows with a text
    ('ask_iface', 8), ('asking', 4), ('answered', 4), ('a_confirm', 8), ('a_info_rsc', 12), ('a_info', 8), ('pad', 4),
    ('eeprom_at', 16), ('eeprom_value', 16), ('eeprom_time', 32), ('char_width', 96), ('fresh_item', 4), ('picked_item', 4),
    ('fresh_time', 8), ('picked_time', 8), ('settings', 40), ('key_corner', 8), ('key_banner', 8), ('seen', 8),
    ('seen_time', 8), ('window_item', 4), ('message', 4), ('toast', 4), ('catcher', 4), ('telling', 4),
    # the open list of choices
    ('open_item', 4), ('a_result', 8), ('themed', 4), ('open_widget', 4), ('open_list', 4), ('spare', 4), ('column', 4),
    ('settings_parent', 4), ('force', 4), ('alignment', 4), ('column_time', 8), ('text_busy', 160), ('text_late', 96),
)
STATE_OFFSET = {}
STATE_SIZE = 0
for _name, _size in STATE_FIELDS:
    STATE_OFFSET[_name] = STATE_SIZE
    STATE_SIZE += _size
assert STATE_SIZE == 7064

# Sony's functions that src/flash.c calls by t_NAME: their addresses ...
FUNCTIONS = {
    'layout': 0x104a214,
    'attr': 0x10722d4,
    'menu': 0x1177848,
    'utf': 0x1073d50,
    'draw': 0x108b88c,
    'wset': 0x100e5b8,
    'iface': 0x108b3cc,
    'ask': 0x104eb78,
}
# ... or a call of them
FUNCTIONS_CALLED_AT = {
    'text': 0x1177e6c,
    'base': 0x10471c4,
    'state': 0x105b264,
    'row': 0x105b0b4,
    # "Enter" and "Back" of Sony's own questions (0x107f220 in the stock module), found through one that both modules have
    'xname': 0x107f220,
    'xset': 0x107f22c,
    'oname': 0x107f23c,
    'oset': 0x107f24c,
    'xshow': 0x107f25c,
    'oshow': 0x107f264,
}
# only in explore_plugin, mostly for the player of the Information Board
BOARD_FUNCTIONS = {
    'add': 0x119fc38,
    'block': 0x119fc18,
    'name': 0x100f7ec,
    'wnew': 0x100da3c,
    'wend': 0x100da14,
}
BOARD_FUNCTIONS_CALLED_AT = {
    'alloc': 0x116f340,
    'view': 0x116d998,
    'widget': 0x1073ac4,
    'new': 0x116f35c,
    'open': 0x116f434,
    'pause': 0x116f450,
    'getfocus': 0x1012b34,
    'seth': 0x1013fa8,
    'launch': 0x118a2a0,
    'queue': 0x1075c88,
    'qfree': 0x1075c44,
    'qbusy': 0x1074ec0,
}

# Sony's Information Board lines, whose kind (x-xmb/xmliboard) our lists and text entries use: (place, our label, is a call)
LINE_HOOKS = (
    (0x1177884, 'if_stub', True),
    (0x1177a2c, 'text_stub', True),
    (0x1177e6c, 'text_stub', True),
    (0x1184d40, 'text_stub', True),
    (0x11872b4, 'text_stub', True),
    (0x1177718, 'run_stub', False),
    (0x1177990, 'menu_stub', True),
    (0x1177798, 'open_stub', False),
    (0x1177dec, 'draw_stub', False),
    (0x1178204, 'act2_stub', False),
)

# More names for icon_notation: numbers of the theme's icons (custom_render_plugin) that Sony's own Settings menu uses
# without a name
ICON_NOTATIONS = {'WNT_XmbItemSetting': 23}
SONY_NOTATIONS = 28


def make_state(page='', place=(0, 0), size=(0, 0), base=b'', url=b''):
    """the first content of struct state. The values are for the Information Board: page of xmb_plugin, position and size on
    it, folder of the board, address to open"""
    assert len(base) < 48 - len('off') and len(url) < 196
    x, y = place
    width, height = size
    content = {
        'size': struct.pack('>ii', int(width), int(height)),
        'base': base,
        'url': url,
        'widget_name': b'xmb_ext_flash',
        'view': b'xmb_plugin',
        'page': page.encode(),
        'pos': struct.pack('>4f', float(x), float(y), 0, 0),
        'dim': struct.pack('>4f', float(width), float(height), 0, 0),
        'word': b''.join(word.ljust(8, b'\0') for word in (b'onoff', b'code', b'ctrl', b'shift', b'alt')),
        'digit': b'0\0\0\0' + b'1\0\0\0',
        'off_file': base + b'off',
        'text_use': b'Use',
        'text_board': b'Information Board',
        'a_fs_path': b'fs_path',
        'a_title': b'title',
        'input_action': b'xmb_ext:input',
        'msg_edit': b'msg_edit',
        'a_module_name': b'module_name',
        'a_ingame': b'ingame',
        'a_confirm': b'confirm',
        'a_info_rsc': b'info_rsc',
        'a_info': b'info',
        'char_width': CHARACTER_WIDTHS,
        'settings': CONSOLE_FOLDER.encode() + b'settings.txt',
        'key_corner': b'corner',
        'key_banner': b'banner',
        'a_result': b'result',
        'text_busy': TEXT_BUSY,
        'text_late': TEXT_LATE,
    }
    result = b''
    for name, length in STATE_FIELDS:
        data = content.get(name, b'')
        assert len(data) <= length, name
        result += data.ljust(length, b'\0')
    return result


class Lines:
    """src/flash.c in a module"""

    def __init__(self, module, state, toc):
        self.module = module
        self.toc = toc
        self.state = module.add_data(state, 16)
        self.code = AddedCode(module, 'flash', self.state)

    def field(self, name):
        return self.state + STATE_OFFSET[name]

    def link_functions(self, others, missing=None):
        """the places where our code calls Sony's. others = {name: address}, missing = label for those this module lacks"""
        at, code = self.module.at, self.code
        functions = {name: at(address) for name, address in FUNCTIONS.items()}
        functions |= {name: self.module.call_target(at(site)) for name, site in FUNCTIONS_CALLED_AT.items()}
        functions |= others
        functions['modid'] = code['pressed_stub']
        functions['ready'] = code['ready0']
        functions['action'] = at(LINE_ACTION) + 8
        for label in code.labels:
            if label.startswith('t_'):
                name = label.removeprefix('t_')
                code.jump(label, functions[name] if name in functions else code[missing], link=True)
        return functions

    def hook_lines(self):
        at = self.module.at
        for site, label, is_a_call in LINE_HOOKS:
            assert not is_a_call or is_branch(self.module.original_word(at(site))), hex(site)
            self.code.hook(at(site), label, link=is_a_call)
        self.code.jump('tail3', at(0x1177dec) + 4)
        self.code.jump('tail4', at(0x1178204) + 4)

    def add_questions(self):
        """Sony's Yes/No screen for lines with "confirm", and windows for result = window"""
        module, code, at = self.module, self.code, self.module.at

        # our interface for the screen, and the two functions that hand it out
        nothing, fill, answer, closed = [code.descriptor(label, self.toc)
                                         for label in ('nothing', 'fill_stub', 'answer_stub', 'closed_stub')]
        interface = module.add_table([nothing, nothing, fill, nothing, nothing, answer, closed, nothing])
        module.add_pointer(self.field('ask_iface'), interface)
        for address, label, back in ((0x1177f3c, 'query_stub', 'tail5'), (0x108b760, 'query2_stub', 'tail6')):
            code.hook(at(address), label, link=False, expect=0xf821ff71)
            code.jump(back, at(address) + 4)

        # the page's "plugin is loaded", and what stands in for vsh's notification function
        loaded = at(0x104c640)
        code.hook(loaded, 'plugged_stub', link=False, expect=0xf821ff81)
        code.jump('tail7', loaded + 4)
        module.add_pointer(self.field('catcher'), code.descriptor('catch_stub', self.toc))

        action = at(LINE_ACTION)
        assert module.original_word(action + 4) == 0x48000004
        code.hook(action, 'pressed_stub', link=False, expect=0x3863ffcc)

    def match_settings_look(self):
        """Our lists look and move like those in Sony's Settings (laid() in src/flash_list.h, and flash_stub.S)"""
        module, code, at = self.module, self.code, self.module.at
        word = module.original_word

        # the icon keeps its size while the side menu is open
        code.hook_call(at(0x104ecc4), at(0x104bc74), 'clear_stub', 'tail8')
        sizes = at(0x105b264)
        shown, = [a for a in range(sizes - 0x60, sizes, 4) if word(a) == 0x38a00001]
        show_band = next(a for a in range(shown, sizes, 4) if is_call(word(a)))  # 0x105b21c in the stock module
        code.hook(show_band, 'band_stub')
        code.jump('tail9', module.call_target(show_band))
        for address in (0x105b264, 0x105b3b4):
            code.hook(at(address), 'zoom_stub')

        # the places of a Settings page for lists with wrenches
        layout = at(0x104a214)
        code.hook(layout + 4, 'laid_stub', link=False, expect=0x7c0802a6)
        code.jump('tail10', layout + 8)
        code.hook(at(0x105b658), 'flag_stub', expect=0xe81d0000)
        code.hook(at(0x106cc84), 'top_stub', expect=0xe9690000)
        code.hook(at(0x105b4ac), 'off_stub', expect=0xef7b0028)
        arrow = at(0x105b340)
        assert is_branch(word(arrow)) and not word(arrow) & 3
        code.hook(arrow, 'arrow_stub', link=False)
        code.jump('tail11', branch_target(arrow, word(arrow)))
        menu_place = at(0x105e680)
        code.hook(menu_place, 'place_stub')
        code.jump('tail12', module.call_target(menu_place))

        # two calls in the function that draws a line
        draw = at(0x108b88c)
        for target, label, back in ((at(0x1074004), 'size_stub', 'tail13'), (at(0x1076d5c), 'file_stub', 'tail14')):
            site, = [a for a in range(draw, draw + 0x520, 4) if word(a) == branch(a, target, link=True)]
            if label == 'file_stub':
                assert word(site - 8) == 0x7f84e378 and word(site - 12) == 0x38600000, hex(site)
            code.hook(site, label)
            code.jump(back, target)


def add_icon_notations(module):
    """Sony's table: number of the icon, its name"""
    table, end_pointer = module.at(0x127c08c), module.at(0x127c088)
    end = table + 8 * SONY_NOTATIONS
    assert module.pointers(end_pointer, 1) == [end]
    entries = []
    for entry in range(table, end, 8):
        entries += [module.original_word(entry), *module.pointers(entry + 4, 1)]
    for name, number in ICON_NOTATIONS.items():
        entries += [number, module.add_string(name)]
    longer = module.add_table(entries)
    module.redirect(table, longer, 2)
    module.redirect(end, longer + 4 * len(entries), 1, end_pointer, end_pointer + 4, (ADDR32,))


def find_toc(module):
    """from one of the module's own descriptors (address and TOC of a function)"""
    function = module.at(0x116e814)
    descriptor, = [module.place_of(r) for r in module.relocations
                   if r.type == ADDR32 and module.target_of(r) == function]
    toc = module.pointers(descriptor, 2)[1]
    assert toc
    return toc


def add_lines_and_board(module, board):
    """for explore_plugin. board = "page,x,y,width,height,folder,address" of the Information Board"""
    at = module.at
    page, x, y, width, height, folder, url = board.split(',', 6)
    toc = find_toc(module)
    lines = Lines(module, make_state(page, (x, y), (width, height), folder.encode(), url.encode()), toc)
    code, field = lines.code, lines.field
    ready, stopping, key, act, shown, nav, pick, text_done = [
        code.descriptor(label, toc) for label in ('ready', 'stopping', 'key_stub', 'act_stub', 'shown_stub', 'nav_stub',
                                                  'pick_stub', 'input_stub')]
    module.add_pointer(field('vtable'), module.add_table([stopping, stopping, ready, stopping]))
    lines.add_questions()
    lines.match_settings_look()
    add_icon_notations(module)
    module.set_data_word(field('themed'), 1)

    others = {name: at(address) for name, address in BOARD_FUNCTIONS.items()}
    others |= {name: module.call_target(at(site)) for name, site in BOARD_FUNCTIONS_CALLED_AT.items()}
    functions = lines.link_functions(others)

    # the word through which the player's "open" is called (an import): named in its third instruction
    open_slot, = [r for r in module.relocations
                  if module.place_of(r) == functions['open'] + 10 and r.type == ADDR16_LO]
    module.add_pointer(field('open_slot'), module.target_of(open_slot))
    module.add_pointer(field('key_handler'), key)
    module.add_pointer(field('iface') + 28, shown)
    module.add_pointer(field('nav_handler'), nav)
    module.add_pointer(field('menu_var'), at(0x12cb2b8))
    module.add_pointer(field('pick_desc'), pick)
    module.add_pointer(field('input_handler'), text_done)
    lines.hook_lines()

    # the player's jobs get a queue of their own
    code.hook(at(0x119f560), 'queue_stub', expect=0x38800000)
    code.hook(at(0x119f684), 'queue_stub', expect=0x38800000)
    code.hook(at(0x1075c58), 'qend_stub', expect=0xe8010090)

    # explore's handler for module_action texts (interface 'ACT0')
    handler = at(0x127a8d4)
    descriptor, = module.pointers(handler, 1)
    function, its_toc = module.pointers(descriptor, 2)
    assert its_toc == toc
    code.jump('tail2', function)
    module.redirect(descriptor, act, 1, handler, handler + 4, (ADDR32,))

    # where our column's XML is loaded. That place may already lead to the app search
    site = at(0x101be44)
    now = module.word(site)
    code.jump('tail', branch_target(site, now))
    code.hook(site, 'stub', expect=now)


def add_lines_in_game(module):
    """for Sony's in-game Network module, the base of our in-game column: without the Information Board, and with lines that
    may run without quitting the game"""
    at = module.at
    toc = module.pointers(module.pointers(at(0x127a8d4), 1)[0], 2)[1]
    assert toc
    lines = Lines(module, make_state(), toc)
    code, field = lines.code, lines.field
    shown, pick, text_done = [code.descriptor(label, toc) for label in ('shown_stub', 'pick_stub', 'input_stub')]

    menu_variable, = [r for r in module.relocations if module.place_of(r) == at(0x1177990) + 4 + 2]
    menu_variable = module.target_of(menu_variable)
    lines.link_functions({'wnew': module.call_target(0x1005ab0), 'wend': module.call_target(0x1005c4c)}, missing='nothing')
    module.add_pointer(field('iface') + 28, shown)
    module.add_pointer(field('menu_var'), menu_variable)
    module.add_pointer(field('pick_desc'), pick)
    module.add_pointer(field('input_handler'), text_done)
    lines.hook_lines()
    lines.add_questions()
    lines.match_settings_look()
    code.hook(0x1005aec, 'quit_stub', expect=0x546304e6)  # the test of the plugin's "must quit the game" bit
