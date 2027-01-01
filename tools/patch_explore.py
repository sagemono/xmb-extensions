"""explore_plugin: reads the XML menus and shows their lines. Gets our column, the app search and all that lines can do.
Also makes the in-game column, from Sony's in-game Network module (explore_category_network), which has the same code."""
from patch_common import COLUMN_ID, AddedCode, Module
from patch_ingame import keep_position
from patch_lines import add_lines_and_board, add_lines_in_game
from prx import ADDR16_HA, ADDR16_LO
from prxedit import BASE, branch, branch_target, is_call

SCAN_STATE_SIZE = 36864  # at least struct work of src/scan.c
COLUMNS = 0x127a4ac      # Sony's table of column descriptors
NETWORK_COLUMN = 7       # its place in that table
UNUSED_FUNCTION = 0x1003634
POSITION_SIZE = 200      # a column's saved position

CONVERT_TEXT = 0x1073d50  # UTF-8 -> text object
GET_ATTRIBUTE = 0x10722d4


# ---- parts from src/ ----

def add_app_search(module):
    """src/scan.c: looks for app menus right before our column's XML is loaded (in sub_101BD4C)"""
    state = module.add_data(bytes(SCAN_STATE_SIZE), 16)
    code = AddedCode(module, 'scan', state)
    code.hook_call(module.at(0x101be44), module.at(0x106b134), 'stub', 'tail')


def add_needs(module):
    """src/needs.c: a line with needs="..." is left out on consoles without that hardware. At the lookup of "key" in the handler
    of <Item> and <Query>"""
    site, end = module.at(0x121bdc4), module.at(0x121bfcc)
    assert is_call(module.word(site)) and module.word(end) == 0xe80100d0
    get_attribute = branch_target(site, module.word(site))  # an import. Many look alike, so its address comes from the call
    code = AddedCode(module, 'needs')
    code.jump('attr', get_attribute, link=True)
    code.jump('drop', end)
    code.hook_call(site, get_attribute, 'stub', 'tail')


def find_info_calls(module):
    """in-game modules: where the attribute "info" of folders and of action items is converted: its name is loaded and the
    attribute read shortly before"""
    convert, get_attribute = module.at(CONVERT_TEXT), module.at(GET_ATTRIBUTE)

    def first_call(start, end, target):
        for a in range(start, end, 4):
            if is_call(module.word(a)) and branch_target(a, module.word(a)) == target:
                return a
        return None

    places = {module.place_of(r) & ~3 for r in module.relocations
              if r.type == ADDR16_LO and module.place_of(r) < module.code_end
              and module.original_bytes(module.target_of(r) - 1, 6) == b'\0info\0'}
    calls = []
    for place in sorted(places):
        call = first_call(place, place + 100, convert)
        if call and first_call(place, place + 20, get_attribute) and call not in calls:
            calls.append(call)
    assert len(calls) == 2, [hex(a) for a in calls]
    return calls


def add_live_values(module, sites):
    """src/values.c: {cpu_temp} and so on in the second line of an entry"""
    for site in sites:
        code = AddedCode(module, 'values')
        code.hook_call(site, module.at(CONVERT_TEXT), 'stub', 'tail', link=True)


def show_free_space(module):
    """USB devices: Sony fills in "Free Space" but draws it with opacity 0"""
    at = module.at
    module.replace(at(0x1139db0), 0x93610098, 0xd3e10098)  # not selected (Sony's name: fo_lbl2_alpha, focus out)

    # selected: load 1.0 one instruction earlier, then store it as the opacity
    site = at(0x1139d68)
    address, = [r for r in module.relocations if module.place_of(r) == site + 6 and r.type == ADDR16_LO]
    address.offset -= 4
    load_one = module.word(site + 4)
    assert load_one >> 16 == 0xc3e9
    module.replace(site, 0x93610088, load_one)
    module.replace(site + 4, load_one, 0xd3e10088)

    # Memory Card Utility and two views like it fade the title of what is not selected: the second line has to go with it
    fill_in = at(0x1139968)
    sites = [a for a in range(BASE + 8, module.code_end - 4, 4)
             if module.original_word(a) == branch(a, fill_in, link=True)
             and module.original_word(a - 8) == 0x7b830020 and module.original_word(a - 4) == 0x7fa4eb78]
    assert len(sites) == 3, sites
    code = AddedCode(module, 'fade2')
    for site in sites:
        code.hook_call(site, fill_in, 'stub', 'tail', link=True)


def set_network_menu(module, url):
    """the top level of the Network column comes from this address, in normal and in debug mode"""
    descriptor = module.pointers(module.at(COLUMNS), 10)[NETWORK_COLUMN]
    start, end = module.pointers(descriptor + 12, 2)
    assert end - start == 40
    normal, debug, debug2, _, normal2 = module.pointers(start, 10)[1::2]
    assert normal == normal2 and debug == debug2
    for address, name in ((normal, 'category_network'), (debug, 'category_network_tool2')):
        text = f'xmb://localhost/%flash/xmb/{name}.xml#root\0'.encode()
        assert module.original_bytes(address, len(text)) == text
    ours = module.add_string(url)
    module.redirect(normal, ours, 2, start, end)
    module.redirect(debug, ours, 2, start, end)


# ---- the column ----

def allow_11_columns(module, ingame):
    at = module.at
    # the list position -> column gets an 11th place, the limits go from 9 to 10
    module.redirect(at(0x12c92b8), module.add_data(bytes(48), 16), 30, at(0x101b0c4), at(0x101cad8))
    for address in (0x101b0c4, 0x101b130, 0x101b170, 0x101b2f0, 0x101b908, 0x101bf24, 0x101c1dc, 0x101c36c, 0x101c3c4,
                    0x101c498, 0x101c5c4, 0x101ca70):
        module.replace(at(address), 0x2b830009, 0x2b83000a)
    module.replace(at(0x101c288), 0x2b9e0009, 0x2b9e000a)
    module.replace(at(0x101b294), 0x2f9f0009, 0x2f9f000a)
    module.replace(at(0x101c2ec), 0x3be00009, 0x3be0000a)
    if not ingame:
        module.replace(at(0x1036fa0), 0x2f9f0009, 0x2f9f000a)


def add_column(module, url, title, ingame=False):
    at = module.at
    allow_11_columns(module, ingame)

    # address of its menu for each mode of the XMB
    address = module.add_string(url)
    menus = []
    for mode in (1, 2, 5, 6):
        menus += [mode, address]
    menu_table = module.add_table(menus)

    # Its descriptor, like Network's, without the name of a text. 0x160000: how far parents move to the left, as in Settings,
    # Music and Users (Video, Game and Network have 0x180000)
    descriptor = module.add_numbers([COLUMN_ID, 0, 0, 0, 0, 0xffffffff, 0, 0, 0, 0, 0x00160000, 0x01000000])
    module.add_pointer(descriptor + 12, menu_table)
    module.add_pointer(descriptor + 16, menu_table + 4 * len(menus))
    columns = module.pointers(at(COLUMNS), 10)
    assert all(columns)
    module.redirect(at(COLUMNS), module.add_table(columns + [descriptor]), 2)
    module.replace(at(0x101b958), 0x3800000b, 0x3800000c)

    # name of a column in commands -> its number. Sony's in-game Network module uses this table in fewer places
    names = module.pointers(at(0x128e8d8), 10)
    assert all(names)
    table, end = module.add_names(names + [module.add_string('custom')])
    module.redirect(at(0x128e8d8), table, 4 if ingame else 6, 0, module.code_end)
    module.redirect(at(0x128e900), end, 2, 0, module.code_end)

    # sub_101BF1C gives a column without a text an empty one: now our title
    empty, start, stop = at(0x1274368), at(0x101bf1c), at(0x101bfd8)
    uses = [r for r in module.relocations if module.target_of(r) == empty and start <= module.place_of(r) < stop]
    assert uses and len(uses) % 2 == 0
    module.redirect(empty, module.add_data(title.encode('utf-16-be') + b'\0\0'), len(uses), start, stop)


def add_to_preload(module):
    """the order in which the XMB loads the columns in the background: ours last"""
    at = module.at
    order = [module.original_word(at(0x12752b0) + 4 * i) for i in range(9)]
    assert order == [0, 8, 7, 9, 6, 5, 4, 3, 2]  # user, psn, network, friend, game, tv, video, music, photo
    table = module.add_numbers(order + [COLUMN_ID])
    start, end = at(0x1068700), at(0x1068864)
    module.redirect(at(0x12752b0), table, 2, start, end)
    module.redirect(at(0x12752d4), table + 4 * len(order + [COLUMN_ID]), 2, start, end)


def save_position(module):
    """Sony has room for the saved positions of 10 columns. Ours goes to a place of its own; the two pieces of code for that
    are in a function that nobody calls"""
    record = module.add_data(bytes(POSITION_SIZE + 8), 16)
    place = module.at(UNUSED_FUNCTION)
    for site, multiply, result, base in ((module.at(0x1067a50), 0x1c6300c8, 3, 24), (module.at(0x1069e50), 0x1d2300c8, 9, 30)):
        # Sony: address = base + 8 + number of the column * 200. base is added afterwards, so it is subtracted here
        code = [
            0x2b830009,                                                   # cmplwi cr7,r3,9
            multiply,                                                     # mulli result,r3,200
            0x409d0010,                                                   # ble cr7,+16
            0x3c000000 | result << 21,                                    # lis result,record-8
            0x38000000 | result << 21 | result << 16,                     # addi result,result,record-8
            0x7c000050 | result << 21 | base << 16 | result << 11,        # subf result,base,result
            branch(place + 24, site + 4),
        ]
        end = place + 4 * len(code)
        module.replace(site, multiply, branch(site, place))
        module.relocations = [r for r in module.relocations if not place <= module.place_of(r) < end]
        for i, word in enumerate(code):
            module.set_word(place + 4 * i, word)
        module.add_relocation(place + 12 + 2, ADDR16_HA, record - 8)
        module.add_relocation(place + 16 + 2, ADDR16_LO, record - 8)
        place = end


# ---- the two modules ----

def explore_plugin(path, url, title, network, board, start=0):
    """returns the changed module. url = menu of our column, network = menu of the Network column, board: see patch_lines.py,
    start: only for tests, the number of the column that is selected at first"""
    module = Module(path)
    at = module.at
    set_network_menu(module, network)
    add_app_search(module)
    add_needs(module)
    add_live_values(module, (at(0x1085558), at(0x108ba64)))  # folders, action items
    add_lines_and_board(module, board)
    show_free_space(module)
    add_column(module, url, title)
    add_to_preload(module)
    if start:
        module.replace(at(0x101c238), 0x80610074, 0x38600000 | start)
    save_position(module)
    return module.build()


def ingame_column(path, url, title):
    """returns the module of our column for the XMB over a game. It is loaded alone, so it has no order of loading"""
    module = Module(path)
    add_needs(module)
    add_live_values(module, find_info_calls(module))
    add_column(module, url, title, ingame=True)

    # saved positions: save, look up, and (only here) restore on coming back
    sites = [a for a in range(BASE, module.code_end, 4) if module.original_word(a) & 0xfc00ffff == 0x1c0000c8]
    assert len(sites) == 3 and {module.at(0x1067a50), module.at(0x1069e50)} < set(sites), [hex(a) for a in sites]
    add_lines_in_game(module)
    keep_position(module, sites)
    return module.build()
