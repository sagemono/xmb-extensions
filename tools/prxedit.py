"""Changes a decrypted PS3 module (PRX): replaces instructions, adds code and data, redirects pointers.

All addresses are those the module has when it is loaded at BASE. A module has two segments: 0 = code and constants,
1 = data. New data goes to the end of segment 1, new code to the end of segment 0.
"""
import struct
from dataclasses import astuple, dataclass

from prx import (ADDR16_HA, ADDR16_LO, ADDR32, RELOCATION, RELOCATION_SIZE, SEGMENT_HEADER, SEGMENT_HEADER_SIZE,
                 SEGMENT_RELOCATIONS, Prx)

BASE = 0x01000000
CODE, DATA = 0, 1
FILE_HEADER_SIZE = 0xF0  # ELF header and three segment headers
POINTER_TYPES = (ADDR32, ADDR16_LO, ADDR16_HA)


# ---- PowerPC branches ----

def branch(site, target, link=False):
    """the instruction at `site` that goes to `target`: b, or bl (a call) with link"""
    return 0x48000000 | ((target - site) & 0x3FFFFFC) | bool(link)


def is_branch(word):
    """b or bl, also with an absolute address"""
    return word >> 26 == 18


def is_call(word):
    return word & 0xFC000003 == 0x48000001


def branch_target(site, word):
    distance = word & 0x3FFFFFC
    if distance & 0x2000000:
        distance -= 0x4000000
    return site + distance


@dataclass(slots=True)
class Relocation:
    """At load time the address of `value` in `value_segment` is written to `offset` in `address_segment`"""
    offset: int
    unknown1: int
    value_segment: int
    address_segment: int
    unknown2: int
    type: int
    value: int


class PrxEdit:
    def __init__(self, path):
        self.original = Prx(path)
        raw = self.original.raw
        code, data = self.original.loaded[:2]
        code_at, code_size = code[2], code[5]
        data_at, data_size, data_memory_size = data[2], data[5], data[6]

        self.header = bytearray(raw[:FILE_HEADER_SIZE])
        self.segments = [list(s) for s in self.original.segments]
        self.code = bytearray(raw[code_at:code_at + code_size])
        self.code_end = BASE + len(self.code)  # of Sony's code; ours comes behind it
        self.data = bytearray(raw[data_at:data_at + data_size]) + bytes(data_memory_size - data_size)
        self.data_start = data[3]
        self._align_data(16)

        table = next(s for s in self.segments if s[0] == SEGMENT_RELOCATIONS)
        self.relocations = [Relocation(*struct.unpack_from(RELOCATION, raw, at))
                            for at in range(table[2], table[2] + table[5], RELOCATION_SIZE)]

    # ---- addresses ----

    def split(self, address):
        """(segment, offset in it) of an address in the original module or in added data"""
        offset = address - BASE
        return (DATA, offset - self.data_start) if offset >= self.data_start else (CODE, offset)

    def place_of(self, relocation):
        """the address that a relocation writes to"""
        return BASE + (self.data_start if relocation.address_segment else 0) + relocation.offset

    def target_of(self, relocation):
        """the address that a relocation writes"""
        return BASE + (self.data_start if relocation.value_segment == 1 else 0) + relocation.value

    # ---- reading ----

    def original_word(self, address):
        """a word of the module as it was, with its relocations applied"""
        return struct.unpack_from('>I', self.original.memory, address - BASE)[0]

    def original_bytes(self, address, size):
        return bytes(self.original.memory[address - BASE:address - BASE + size])

    def word(self, address):
        """a word of segment 0 as it is now"""
        return struct.unpack_from('>I', self.code, address - BASE)[0]

    def call_target(self, site):
        """where Sony's call at `site` goes"""
        word = self.original_word(site)
        assert is_call(word), hex(site)
        return branch_target(site, word)

    def pointers(self, address, count):
        """the targets of `count` pointers in a row; 0 where there is none"""
        targets = {self.place_of(r): self.target_of(r) for r in self.relocations if r.type == ADDR32}
        return [targets.get(address + 4 * i, 0) for i in range(count)]

    # ---- code ----

    def set_word(self, address, word):
        struct.pack_into('>I', self.code, address - BASE, word)

    def replace(self, address, old, new):
        """replaces an instruction, but only if it is the one we expect"""
        found = self.word(address)
        assert found == old, (hex(address), f'{found:08x}')
        self.set_word(address, new)

    def add_code(self, code):
        """returns its address. Segment 1 moves up when the file is built (relocations count from the segment's start), so the
        new code may have addresses that belonged to segment 1 before: never give them to split()"""
        self.code += bytes(-len(self.code) % 16)
        address = BASE + len(self.code)
        self.code += code
        return address

    # ---- data ----

    def _align_data(self, alignment):
        self.data += bytes(-len(self.data) % alignment)

    def add_data(self, data, alignment=8):
        """returns its address"""
        self._align_data(alignment)
        address = BASE + self.data_start + len(self.data)
        self.data += data
        return address

    def add_string(self, text):
        return self.add_data(text.encode() + b'\0')

    def set_data_word(self, address, word):
        struct.pack_into('>I', self.data, address - BASE - self.data_start, word)

    def add_numbers(self, values):
        """an array of words; returns its address"""
        return self.add_data(b''.join(struct.pack('>I', v & 0xFFFFFFFF) for v in values), 4)

    def add_table(self, values):
        """an array of words in which every address (a value from BASE on) becomes a pointer; returns its address"""
        table = self.add_numbers([0 if v >= BASE else v for v in values])
        for i, value in enumerate(values):
            if value >= BASE:
                self.add_pointer(table + 4 * i, value)
        return table

    def add_names(self, names):
        """Sony's tables of names end with a word that holds its own address; returns (address of the table, of its end)"""
        table = self.add_table(names)
        end = self.add_table([0])
        assert end == table + 4 * len(names)
        self.add_pointer(end, end)
        return table, end

    def add_descriptor(self, function, toc):
        """what a function pointer points at: address and TOC of the function, which is code added with add_code()"""
        descriptor = self.add_data(bytes(8))
        self.relocations.append(Relocation(self.split(descriptor)[1], 0, CODE, DATA, 0, ADDR32, function - BASE))
        self.add_pointer(descriptor + 4, toc)
        return descriptor

    # ---- relocations ----

    def add_relocation(self, place, type_, target):
        address_segment, offset = self.split(place)
        value_segment, value = self.split(target)
        self.relocations.append(Relocation(offset, 0, value_segment, address_segment, 0, type_, value))

    def add_pointer(self, place, target):
        self.add_relocation(place, ADDR32, target)

    def add_data_address(self, high, low, target):
        """the instructions at `high` and `low` (lis, addi; in added code) get the two halves of an address in segment 1"""
        segment, value = self.split(target)
        assert segment == DATA
        for instruction, type_ in ((high, ADDR16_HA), (low, ADDR16_LO)):
            self.relocations.append(Relocation(instruction + 2 - BASE, 0, DATA, CODE, 0, type_, value))

    def redirect(self, old, new, count, start=0, end=1 << 32, types=POINTER_TYPES):
        """makes everything between `start` and `end` that points at `old` point at `new`; it has to be `count` places"""
        found = 0
        for r in self.relocations:
            if r.type in types and self.target_of(r) == old and start <= self.place_of(r) < end:
                r.value_segment, r.value = self.split(new)
                found += 1
        assert found == count, (hex(old), found, count)

    # ---- result ----

    def build(self):
        """returns the changed module"""
        self._align_data(16)
        relocations = b''.join(struct.pack(RELOCATION, *astuple(r)) for r in self.relocations)
        data_at = (FILE_HEADER_SIZE + len(self.code) + 15) & ~15
        relocations_at = data_at + len(self.data)

        code_header, data_header, relocations_header = self.segments[:3]
        code_header[2] = FILE_HEADER_SIZE
        code_header[5] = code_header[6] = len(self.code)
        data_header[2] = data_at
        data_header[3] = max(self.data_start, (len(self.code) + 15) & ~15)
        data_header[5] = data_header[6] = len(self.data)
        relocations_header[2] = relocations_at
        relocations_header[5] = len(relocations)
        for i, segment in enumerate(self.segments):
            struct.pack_into(SEGMENT_HEADER, self.header, 64 + SEGMENT_HEADER_SIZE * i, *segment)

        start = bytes(self.header) + bytes(self.code)
        return start + bytes(data_at - len(start)) + bytes(self.data) + relocations
