"""xmb_ingame: the XMB that opens over a running game. Gets our column and may start more plugins.
The addresses are those of Sony's 4.93 module, which is the same file in CEX and D-PEX."""
import struct
from typing import NamedTuple

from patch_common import COLUMN_WIDGET, AddedCode, longer_mode_rows
from prxedit import PrxEdit, branch

OBJECT_SIZE = 4144     # of the module's state
POSITIONS = 0x588      # the saved positions in it, 200 bytes for each column
OUR_POSITION = 0x1040  # ours goes behind Sony's part
POSITION_SIZE = 200

COLUMN_FILES = 0x101671c  # Sony's table: layout, module and two memory sizes for each column
PLUGINS = 0x1016708       # Sony's list of plugins that may run over a game


class Plugin(NamedTuple):
    """flags: as in the normal XMB, without the "must quit the game" bit. memory: {offset in its setup: value}

    116 = private heap, out of the 3 MB that all in-game plugins and columns share
    124 = picture memory
    132 = kind of picture memory: 1 as in Sony's in-game trophy list and columns. With 0 the XMB asks for the RSX's own memory,
          which belongs to the game: the plugin never starts and the clock turns forever
    """
    number: int
    name: str
    flags: int
    memory: dict


# A heap of 128 KB is too small for xai_plugin's layout, 192 are enough; 64 KB for pictures are enough. Together with our
# column this is far below Game + trophy list
OUR_PLUGINS = (
    Plugin(29, 'xai_plugin', 0x81, {188: 12, 132: 1, 124: 0x20000, 116: 0x40000}),
    Plugin(52, 'kensaku_plugin', 0x80, {188: 0x4c, 132: 1, 124: 0x10000, 116: 0x10000}),
)


def keep_position(module, sites):
    """At each site Sony calculates number of the column * 200 (mulli rD,rA,200). For ours the result leads to OUR_POSITION.
    Does not touch the condition register; r12 is free at these places"""
    difference = OUR_POSITION - POSITIONS - 10 * POSITION_SIZE
    for site in sites:
        multiply = module.word(site)
        assert multiply >> 26 == 7 and multiply & 0xffff == POSITION_SIZE, (hex(site), hex(multiply))
        result, number = multiply >> 21 & 31, multiply >> 16 & 31
        code = module.add_code(bytes(28))
        for i, word in enumerate((
                0x3980fff6 | number << 16,                 # addi r12,number,-10
                0x7d8c0034,                                # cntlzw r12,r12
                0x558cd97e,                                # srwi r12,r12,5      1 for column 10, otherwise 0
                0x1d8c0000 | difference,                   # mulli r12,r12,difference
                multiply,
                0x7c006214 | result << 21 | result << 16,  # add result,result,r12
                branch(code + 24, site + 4))):
            module.set_word(code + 4 * i, word)
        module.replace(site, multiply, branch(site, code))


def add_plugins(module):
    """xmb_ingame knows only 5 plugins. A line that asks for any other gets "you must quit the game" """
    old = module.pointers(PLUGINS, 5)
    assert all(old) and [module.original_word(record) for record in old] == [0, 1, 2, 20, 37]
    its_setup, = module.pointers(old[4] + 8, 1)
    toc = module.pointers(its_setup, 2)[1]
    assert toc

    records = []
    for plugin in OUR_PLUGINS:
        # the function that fills in the memory setup at r3
        code = []
        for offset, value in plugin.memory.items():
            assert value < 0x8000 or not value & 0xffff
            load = 0x3c000000 | value >> 16 if value >= 0x10000 else 0x38000000 | value  # lis or li r0,value
            code += [load, 0x90030000 | offset]                                          # stw r0,offset(r3)
        code.append(0x4e800020)                                                          # blr
        setup = module.add_descriptor(module.add_code(struct.pack(f'>{len(code)}I', *code)), toc)
        name = module.add_string(plugin.name)
        layout = module.add_string(f'/dev_flash/vsh/resource/{plugin.name}.rco')
        file = module.add_string(f'/dev_flash/vsh/module/{plugin.name}.sprx')
        records.append(module.add_table([plugin.number, name, setup, 0, 0, plugin.flags, layout, file, 1, 1, 0, 0, 0, 0]))

    table, end = module.add_names(old + records)
    find_plugin = 0x1012850
    module.redirect(PLUGINS, table, 4, find_plugin, 0x1012a04)
    module.redirect(PLUGINS + 4 * len(old), end, 2, 0x1012968, 0x1012a04)
    count, = [a for a in range(find_plugin, find_plugin + 76, 4)
              if module.original_word(a) & 0xfc1fffff == 0x38000006]  # li rX,6
    module.replace(count, module.original_word(count), module.original_word(count) + len(records))


def add_column_files(module, file, layout, memory):
    """the paths and memory sizes of our column's module"""
    files = []
    for i in range(10):
        entry = COLUMN_FILES + 16 * i
        its_layout, its_file = module.pointers(entry, 2)
        assert its_layout and its_file
        files += [its_layout, its_file, module.original_word(entry + 8), module.original_word(entry + 12)]
    files += [module.add_string(layout), module.add_string(file), *memory]
    module.redirect(COLUMN_FILES, module.add_table(files), 2, 0x1012a04, 0x1012b00)


def xmb_ingame(path, file, layout, memory):
    """Returns the changed module. file, layout = paths of our column on the console, memory = its two memory sizes.
    Sony's limits: the first up to 0x280000, the second up to 0xc0000, together up to 0x300000 (only one column is loaded at a
    time)"""
    assert memory[0] <= 0x280000 and memory[1] <= 0xc0000 and sum(memory) <= 0x300000
    module = PrxEdit(path)

    # name of the widget -> number of the column
    names = module.pointers(0x101652c, 10)
    assert all(names)
    table, end = module.add_names(names + [module.add_string(COLUMN_WIDGET)])
    module.redirect(0x101652c, table, 4, 0, module.code_end)
    module.redirect(0x1016554, end, 2, 0, module.code_end)

    module.redirect(0x1016500, longer_mode_rows(module, 0x1016500), 2)
    add_column_files(module, file, layout, memory)

    # 11 columns with TV; the caller's list has room
    module.replace(0x10005ac, 0x2f9f0009, 0x2f9f000a)
    module.replace(0x1000640, 0x2f9f0009, 0x2f9f000a)
    module.replace(0x1007788, 0x2fbe000a, 0x2fbe000b)
    keep_position(module, [0x1002088, 0x1002174, 0x100435c, 0x10058a4, 0x1005960])
    add_plugins(module)

    # the state gets bigger, and the new part is cleared
    module.replace(0x1004a44, 0x38600000 | OBJECT_SIZE, 0x38600000 | (OUR_POSITION + POSITION_SIZE + 8))
    AddedCode(module, 'bigobj').hook_call(0x1004a50, 0x1012bbc, 'stub', 'tail', link=True)
    return module.build()
