"""kensaku_plugin, Sony's Internet Search: its on-screen keyboard becomes usable for our text entries (src/kensaku_stub.S).
The module is the same file in Sony's and Evilnat's 4.93."""
from patch_common import AddedCode
from prxedit import BASE, CODE, PrxEdit, branch_target, is_branch
from prx import ADDR32

CALL_STRCMP = 0x100041c    # which kind of search is asked for
CALL_COPY = 0x100123c      # copies the options of the keyboard
CLOSED = 0x10012bc         # called when the keyboard was closed
CLOSED_POINTER = 0x1005840


def kensaku_plugin(path):
    """returns the changed module"""
    module = PrxEdit(path)
    targets = {}
    for site in (CALL_STRCMP, CALL_COPY):
        assert is_branch(module.word(site))
        targets[site] = branch_target(site, module.word(site))

    state = module.add_data(bytes(16), 16)
    code = AddedCode(module, 'kensaku', state)
    code.jump('t_strcmp', targets[CALL_STRCMP])
    code.jump('t_copy', targets[CALL_COPY])
    code.jump('t_closed', CLOSED)
    code.hook(CALL_STRCMP, 'which')
    code.hook(CALL_COPY, 'params')
    code.hook(0x10011a0, 'behind', expect=0x38600180)
    code.hook(0x100438c, 'kind', expect=0x911d1894)

    pointer, = [r for r in module.relocations if module.place_of(r) == CLOSED_POINTER and r.type == ADDR32]
    assert module.target_of(pointer) == CLOSED
    pointer.value_segment, pointer.value = CODE, code['closed'] - BASE
    return module.build()
