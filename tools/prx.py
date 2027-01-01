"""Reads a decrypted PS3 module (PRX) and applies its relocations, as if it were loaded at a chosen address.
Can also write a plain ELF file for a disassembler.

usage: prx.py in.prx out.elf [base]
"""
import struct
import sys
from collections import Counter

ELF_HEADER_SIZE = 64
SEGMENT_HEADER = '>IIQQQQQQ'  # type, flags, offset, address, physical address, size in the file, size in memory, alignment
SEGMENT_HEADER_SIZE = 56
SEGMENT_LOAD = 1
SEGMENT_RELOCATIONS = 0x700000A4

# offset, unknown, segment of the value, segment of the address, unknown, type, value
RELOCATION = '>QHBBHHQ'
RELOCATION_SIZE = 24
NO_SEGMENT = 0xFF

# relocation types of 64-bit PowerPC
ADDR32 = 1
ADDR16_LO = 4
ADDR16_HI = 5
ADDR16_HA = 6
REL24 = 10
REL14 = 11
ADDR64 = 38
REL16_LO_DS = 44
ADDR16_LO_DS = 57


class Prx:
    """raw = the file, memory = its segments with all relocations applied"""

    def __init__(self, path, base=0x01000000):
        with open(path, 'rb') as f:
            self.raw = f.read()
        self.base = base

        table = struct.unpack_from('>Q', self.raw, 32)[0]
        count = struct.unpack_from('>H', self.raw, 56)[0]
        self.segments = [struct.unpack_from(SEGMENT_HEADER, self.raw, table + i * SEGMENT_HEADER_SIZE)
                         for i in range(count)]
        self.loaded = [s for s in self.segments if s[0] == SEGMENT_LOAD]

        self.memory = bytearray(max(address + size for _, _, _, address, _, _, size, _ in self.loaded))
        for _, _, offset, address, _, file_size, _, _ in self.loaded:
            self.memory[address:address + file_size] = self.raw[offset:offset + file_size]

        self.relocations = []  # (offset in memory, type, value)
        for kind, _, offset, _, _, file_size, _, _ in self.segments:
            if kind != SEGMENT_RELOCATIONS:
                continue
            for at in range(offset, offset + file_size, RELOCATION_SIZE):
                where, _, value_segment, address_segment, _, type_, value = struct.unpack_from(RELOCATION, self.raw, at)
                self._relocate(where, value_segment, address_segment, type_, value)

    def _relocate(self, where, value_segment, address_segment, type_, value):
        memory = self.memory
        if address_segment < len(self.loaded):
            where += self.loaded[address_segment][3]
        if value_segment != NO_SEGMENT:
            value += self.base + self.loaded[value_segment][3]
        distance = value - (where + self.base)

        if type_ == ADDR32:
            struct.pack_into('>I', memory, where, value & 0xFFFFFFFF)
        elif type_ == ADDR16_LO:
            struct.pack_into('>H', memory, where, value & 0xFFFF)
        elif type_ == ADDR16_HI:
            struct.pack_into('>H', memory, where, (value >> 16) & 0xFFFF)
        elif type_ == ADDR16_HA:
            struct.pack_into('>H', memory, where, ((value + 0x8000) >> 16) & 0xFFFF)
        elif type_ == REL24:
            word = struct.unpack_from('>I', memory, where)[0]
            struct.pack_into('>I', memory, where, (word & ~0x3FFFFFC) | (distance & 0x3FFFFFC))
        elif type_ == REL14:
            word = struct.unpack_from('>I', memory, where)[0]
            struct.pack_into('>I', memory, where, (word & ~0xFFFC) | (distance & 0xFFFC))
        elif type_ == ADDR64:
            struct.pack_into('>Q', memory, where, value)
        elif type_ in (REL16_LO_DS, ADDR16_LO_DS):
            half = struct.unpack_from('>H', memory, where)[0]
            struct.pack_into('>H', memory, where, (half & 3) | (value & 0xFFFC))
        self.relocations.append((where, type_, value))

    def write_elf(self, path):
        first_segment_at = 0x1000
        headers = b''
        body = b''
        for _, flags, _, address, _, file_size, size, _ in self.loaded:
            headers += struct.pack(SEGMENT_HEADER, SEGMENT_LOAD, flags & 7, first_segment_at + len(body),
                                   self.base + address, self.base + address, file_size, size, 0x10)
            body += bytes(self.memory[address:address + file_size])
            body += bytes(-len(body) % 16)

        identification = b'\x7fELF\x02\x02\x01' + bytes(9)  # 64 bit, big endian
        elf_header = identification + struct.pack('>HHIQQQIHHHHHH', 2, 21, 1, 0, ELF_HEADER_SIZE, 0, 0, ELF_HEADER_SIZE,
                                                  SEGMENT_HEADER_SIZE, len(self.loaded), 64, 0, 0)
        start = elf_header + headers
        with open(path, 'wb') as f:
            f.write(start + bytes(first_segment_at - len(start)) + body)


def main():
    base = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x01000000
    prx = Prx(sys.argv[1], base)
    print('reloc types', Counter(type_ for _, type_, _ in prx.relocations))
    prx.write_elf(sys.argv[2])


if __name__ == '__main__':
    main()
