"""xmb_plugin: draws the row of columns, the clock and the corner text. Gets an 11th column and src/corner.c."""
from patch_common import COLUMN_PICTURE, COLUMN_WIDGET, AddedCode, Module, longer_mode_rows

CORNER_STATE_SIZE = 2960  # at least struct state of src/corner.c
CORNER_CLOCK = 40         # offsets in it
CORNER_TICK = 44

# Sony's functions that src/corner.c calls: (D-PEX 4.93, CEX 4.93; the same file in Sony's and Evilnat's CEX firmware)
CORNER_FUNCTIONS = {
    'texts': (0x100346c, 0x1002490),
    'reload': (0x100da70, 0x100c590),
    'next': (0x100beb4, 0x100a9d4),
    'start': (0x1017144, 0x1015c58),
    'drop': (0x10171ec, 0x1015d00),
    'free': (0x1018bf4, 0x1017698),
    'make': (0x100d0e8, 0x100bc08),
    'page': (0x10036bc, 0x10026e0),
    'view': (0x101852c, 0x1017040),
    'find': (0x1017dbc, 0x10168d0),
    'widget': (0x101836c, 0x1016e80),
    'string': (0x1005774, 0x10046c4),
    'unstring': (0x10053a0, 0x10042f0),
    'base': (0x100bb98, 0x100a6b8),
    'scale': (0x100bbd4, 0x100a6f4),
    'alloc': (0x1017a04, 0x1016518),
    'phtext': (0x1017e9c, 0x10169b0),
    'name': (0x1002978, 0x100199c),
    'rgb': (0x1004e18, 0x1003d3c),
    'timer': (0x10058cc, 0x1003fe8),
    'never': (0x1004df4, 0x1003d18),
}


def allow_11_columns(module):
    """Sony has 10 columns at most, and so 10 places in lists on the stack. With TV and ours there are 11"""
    for address, old, new in (
            # the loops of sub_10021DC and sub_1002264
            (0x100223c, 0x2f9f0009, 0x2f9f000a),
            (0x10022d0, 0x2f9f0009, 0x2f9f000a),
            # sub_1007548 fills its caller's list
            (0x1007614, 0x2fbe000a, 0x2fbe000b),

            # sub_1008E38: list 1 at r1+0x70 now ends at 0x9c; list 2 moves from 0x98 to 0x9c (its end overlaps list 3, which
            # is cleared only after list 2 is done); list 3 at r1+0xc0 grows into unused space (0xe8 to 0xef), cleared with
            # a third stvx
            (0x1008f9c, 0x90090028, 0x9009002c),
            (0x1008fe0, 0x38010098, 0x3801009c),
            (0x1008ff0, 0x3800000a, 0x3800000b),
            (0x10090a0, 0x38000000, 0x380000e0),
            (0x10090a4, 0xf80100e0, 0x7c0101ce),
            (0x1009204, 0x3800000a, 0x3800000b),
            (0x1009238, 0x2f9d0024, 0x2f9d0028),

            # sub_1008ADC: one list at r1+0x70, unused space up to 0xa7
            (0x1008c14, 0x38000000, 0x38000090),
            (0x1008c18, 0xf8010090, 0x7c0101ce),
            (0x1008d50, 0x3800000a, 0x3800000b),
            (0x1008d84, 0x2f9e0024, 0x2f9e0028)):
        module.replace(module.at(address), old, new)


def add_column(module):
    at = module.at

    # name of the widget -> number of the column
    names = module.pointers(at(0x101a814), 10)
    assert all(names)
    table, end = module.add_names(names + [module.add_string(COLUMN_WIDGET)])
    module.redirect(at(0x101a814), table, 4, 0, module.code_end)
    module.redirect(at(0x101a83c), end, 2, 0, module.code_end)

    # which columns exist in which mode
    module.redirect(at(0x101a71c), longer_mode_rows(module, at(0x101a71c)), 2)

    # number of the icon for each column
    icons = [module.original_word(at(0x101a0f8) + 4 * i) for i in range(10)]
    module.redirect(at(0x101a0f8), module.add_numbers(icons + [0]), 2)
    module.replace(at(0x1006fa0), 0x2b1f0009, 0x2b1f000a)

    # its picture is in the layout under a name of its own, like the one of the PSN column
    picture = module.add_string(COLUMN_PICTURE)
    pictures = module.pointers(at(0x101a6f4), 10)
    module.redirect(at(0x101a6f4), module.add_table(pictures + [picture]), 2)
    module.replace(at(0x1007088), 0x2b1f0009, 0x2b1f000a)

    allow_11_columns(module)


def add_corner(module):
    """The corner text, the banner and the charge of the controller (src/corner.c).
    Only the D-PEX module has Sony's corner text; in CEX we make our own"""
    is_cex = b'ip_text\0' not in module.original.memory

    def either(dpex, cex):
        return cex if is_cex else dpex

    functions = {name: either(*addresses) for name, addresses in CORNER_FUNCTIONS.items()}
    state = module.add_data(bytes(CORNER_STATE_SIZE), 16)
    code = AddedCode(module, 'corner', state)
    module.add_pointer(state + CORNER_CLOCK, either(0x101e134, 0x101bed4))  # where the module keeps its clock object
    for name, address in functions.items():
        code.jump('t_' + name, address, link=True)
    assert (module.word(functions['texts']), module.word(functions['texts'] + 4)) == (0x3c800001, 0x7c0802a6)
    assert (module.word(functions['reload']), module.word(functions['reload'] + 4)) == (0xf821ff61, 0x7c0802a6)

    # Banner: a text starts to run from distance 0 instead of the width of the box (f31 is 0.0 there), so only a text that
    # does not fit runs
    for site in either((0x100d74c, 0x100d7f0), (0x100c26c, 0x100c310)):
        module.replace(site, 0xc0210084, 0xfc20f890)

    if is_cex:
        toc = module.pointers(0x101ba6c, 2)[1]
        assert toc
        module.add_pointer(state + CORNER_TICK, code.descriptor('tick_stub', toc))
        code.hook_call(0x1009fb8, 0x1005a0c, 'make_stub', 'tail4', link=True)  # the clock is made
    else:
        code.hook_call(0x1005a90, 0x1005774, 'stub', 'tail')                   # Sony's text is drawn
    code.hook_call(*either((0x100113c, 0x1016c50), (0x10001b0, 0x1015764)), 'stop_stub', 'tail2')  # the plugin stops
    code.hook_call(*either((0x1001264, 0x1007a1c), (0x10002d8, 0x10064f8)), 'end_stub', 'tail3')   # the XMB goes away


def xmb_plugin(path, force_tv=False):
    """returns the changed module. force_tv: only for tests, the TV column is always visible"""
    module = Module(path)
    add_column(module)
    if force_tv:
        module.replace(module.at(0x1008a3c), 0x38000001, 0x38000002)
    add_corner(module)
    return module.build()
