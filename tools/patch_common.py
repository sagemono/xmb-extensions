"""What the patch_*.py scripts have in common: the module that is changed, and our code in it."""
import atexit
import hashlib
import json
import os

import scancode
from port import Port
from prxedit import PrxEdit, branch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSOLE_FOLDER = '/dev_hdd0/vsh/xmb_ext/'
COLUMN_ID = 10                # of our column; Sony's are 0 to 9
COLUMN_WIDGET = 'list_custom'  # its node in the layouts (rco_addlist.py)
COLUMN_PICTURE = 'tex_custom'

# Modes of the XMB in which our column is shown
MODES_WITH_COLUMN = {1, 2, 5, 6, 8}


class Module(PrxEdit):
    """An xmb_plugin or explore_plugin of any firmware we know.

    The addresses in the scripts are those of Sony's 4.93 CEX modules; at() gives the same place in this one. The answers
    are stored in maps/HASH.json. Only for a module without such a file Sony's CEX module is needed, to compare with.
    """

    def __init__(self, path, stock=None):
        super().__init__(path)
        name = os.path.basename(path)
        self.name = 'xmb_plugin' if 'xmb_plugin' in name else 'explore_plugin'
        self.path = path
        self.stock = stock or f'{ROOT}/.work/re/493/{self.name}.prx'
        self.port = None
        self.map_path = f'{ROOT}/maps/{hashlib.sha256(self.original.raw).hexdigest()[:16]}.json'
        self.known = {}
        if 'MAKE_MAPS' in os.environ:  # see make_maps.py
            atexit.register(self._save_map)
        elif os.path.exists(self.map_path):
            with open(self.map_path) as f:
                self.known = {int(a, 16): int(v, 16) for a, v in json.load(f)['at'].items()}

    def at(self, address):
        if address not in self.known:
            if not self.port:
                if not os.path.exists(self.stock):
                    raise SystemExit(f'{os.path.basename(self.path)} is not from a firmware that XMB Extensions knows '
                                     f'(address {address:x}).')
                self.port = Port(self.stock, self.path)
            place = self.port.find(address)
            assert place, ('no unique match for', hex(address), self.path)
            self.known[address] = place
        return self.known[address]

    def _save_map(self):
        os.makedirs(ROOT + '/maps', exist_ok=True)
        places = {hex(address): hex(place) for address, place in sorted(self.known.items())}
        with open(self.map_path, 'w') as f:
            json.dump({'module': self.name, 'at': places}, f, indent=0)


class AddedCode:
    """One part of src/ (see scancode.py), appended to a module. code['label'] is the address of a label.

    The labels are in src/NAME_stub.S. Instructions named hi, lo, hi2, lo2 ... load the address of the part's state.
    """

    def __init__(self, module, name, state=None):
        self.module = module
        code, labels = scancode.load(name)
        start = module.add_code(code)
        self.labels = {label: start + offset for label, offset in labels.items()}
        if state is not None:
            for number in ('', *range(1, 100)):
                if f'hi{number}' in self.labels:
                    module.add_data_address(self[f'hi{number}'], self[f'lo{number}'], state)

    def __getitem__(self, label):
        return self.labels[label]

    def jump(self, label, target, link=False):
        """our code goes on to `target` at this label"""
        self.module.set_word(self[label], branch(self[label], target, link))

    def hook(self, site, label, link=True, expect=None):
        """Sony's code at `site` goes to our label. expect = the instruction that has to be there"""
        if expect is None:
            expect = self.module.original_word(site)
        self.module.replace(site, expect, branch(site, self[label], link))

    def hook_call(self, site, target, label, back, link=False):
        """as above, for a call of `target`; at the label `back` our code goes on to `target`"""
        self.hook(site, label, expect=branch(site, target, link=True))
        self.jump(back, target, link)

    def descriptor(self, label, toc):
        return self.module.add_descriptor(self[label], toc)


def longer_mode_rows(module, table):
    """Sony's table: for each of 11 modes a row of 10 numbers, one for each column. Returns a table with rows of 11"""
    rows = module.pointers(table, 11)
    longer = {}
    for row in dict.fromkeys(rows):
        modes = {mode for mode, its_row in enumerate(rows) if its_row == row}
        columns = [module.original_word(row + 4 * i) for i in range(10)]
        longer[row] = module.add_numbers(columns + [2 if modes <= MODES_WITH_COLUMN else -1])
    return module.add_table([longer[row] for row in rows])
