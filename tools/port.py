"""Finds the places of one module in another build of the same module, by comparing the code.
The addresses in the patch_*.py scripts are those of Sony's 4.93 CEX modules; this is how they are found in other firmwares.

usage: port.py reference.prx other.prx address...
"""
import struct
import sys

from prx import ADDR16_HA, ADDR16_LO, ADDR32
from prxedit import BASE, PrxEdit, is_branch

RETURN = 0x4E800020  # blr
PATTERN_LENGTHS = (8, 14, 24, 40, 70, 120)  # instructions that have to agree, tried one after the other
ENOUGH_VOTES = 6


class Code:
    """The instructions of a module without the parts that differ when only the layout changed"""

    def __init__(self, path):
        module = PrxEdit(path)
        count = len(module.code) // 4
        self.words = list(struct.unpack(f'>{count}I', module.code[:count * 4]))
        self.relocations = {}  # index of the word: (type, target)
        for r in module.relocations:
            if not r.address_segment and r.type in (ADDR32, ADDR16_LO, ADDR16_HA):
                self.relocations[r.offset // 4] = (r.type, module.target_of(r))

        for i, (type_, _) in self.relocations.items():
            self.words[i] = 0xDEADBEEF if type_ == ADDR32 else (self.words[i] & 0xFFFF0000) | 0xDEAD
        for i, word in enumerate(self.words):
            if is_branch(word):
                self.words[i] = word & 0xFC000003


class Port:
    def __init__(self, reference, other):
        self.reference = Code(reference)
        self.other = Code(other)
        self.found = {}
        self.code_length = 1 + max(i for i, word in enumerate(self.reference.words) if word == RETURN)
        self.places = {}  # word: where it is in the other module
        for i, word in enumerate(self.other.words):
            self.places.setdefault(word, []).append(i)

    def find(self, address):
        """the same place in the other module, or None"""
        if address not in self.found:
            is_data = (address - BASE) // 4 >= self.code_length
            self.found[address] = self._find_data(address) if is_data else self._find_code(address)
        return self.found[address]

    def _find_code(self, address):
        index = (address - BASE) // 4
        reference, other = self.reference.words, self.other.words
        for length in PATTERN_LENGTHS:
            for before in (length // 2, 0, length - 1):  # the place is in the middle, at the start, at the end of the pattern
                start = index - before
                if start < 0:
                    continue
                pattern = reference[start:start + length]
                rarest = min(range(length), key=lambda i: len(self.places.get(pattern[i], ())))
                hits = [place - rarest for place in self.places.get(pattern[rarest], ())
                        if other[place - rarest:place - rarest + length] == pattern]
                if len(hits) == 1:
                    return BASE + 4 * (hits[0] + before)
        return None

    def _find_data(self, address):
        """through the instructions that load this address; all of them have to agree"""
        votes = {}
        for i, (type_, target) in self.reference.relocations.items():
            if target != address or type_ not in (ADDR16_LO, ADDR16_HA):
                continue
            place = self._find_code(BASE + 4 * i)
            if place and (place - BASE) // 4 in self.other.relocations:
                other_target = self.other.relocations[(place - BASE) // 4][1]
                votes.setdefault(other_target, []).append(hex(BASE + 4 * i))
            if sum(map(len, votes.values())) >= ENOUGH_VOTES:
                break
        assert len(votes) <= 1, ('ambiguous', hex(address), votes)
        return next(iter(votes), None)


def main():
    port = Port(*sys.argv[1:3])
    print('code end', hex(BASE + 4 * port.code_length))
    for text in sys.argv[3:]:
        place = port.find(int(text, 0))
        print(text, '->', hex(place) if place else None)


if __name__ == '__main__':
    main()
