"""The PS3's layout files (RCO): pages, pictures and texts of a plugin. What the rco_*.py scripts have in common.

usage: rco.py FILE.rco     prints the tree of a file

A file is: header, tree (zlib), texts (one zlib block for each language), pictures. Positions in the header and inside the
tree count from the start of the file as if the tree were not packed; links between nodes are distances.

A node of the tree (words): 0 type, 4 label, 8 size of this part, 12 first child, 16 number of children, 20 next sibling,
24 previous sibling, 28 parent; then, from 0x28 on, what belongs to its type.
"""
import struct
import sys
import zlib

HEADER = '>41I'
HEADER_SIZE = 0xA4
TREE_AT = HEADER_SIZE + 12  # after the sizes: packed, unpacked, longest text block
NONE = 0xFFFFFFFF

# numbers of header words; those marked * are followed by a size
PICTURES = 9
OBJECTS = 12
TEXT_DATA = 14      # * position in the file
LABELS = 16         # *
EVENTS = 18         # *
TEXT_INDEX = 20     # * the three indexes are hash tables of node positions
PICTURE_INDEX = 22  # *
SOUND_INDEX = 24    # *
MODEL_INDEX = 26    # *
OBJECT_INDEX = 28   # *
MOTION_INDEX = 30   # *
PICTURE_DATA = 32   # * position in the file
TEXTS = 6
TREE_POSITIONS = (4, 5, TEXTS, 7, 8, PICTURES, 10, 11, OBJECTS, 13, LABELS, EVENTS, TEXT_INDEX, PICTURE_INDEX, SOUND_INDEX,
                  MODEL_INDEX, OBJECT_INDEX, MOTION_INDEX)

# offsets in a node
LABEL = 4
FIRST_CHILD = 12
CHILDREN = 16
NEXT = 20
PREVIOUS = 24
PARENT = 28
CONTENT = 0x28

PICTURE_TYPE = 4  # first byte of a picture node

# how an object names something: this word, then a position or a number
LINK_TEXT = 0x04010000
LINK_PICTURE = 0x04020000
LINK_NOTHING = 0xFFFF0000


def get_word(data, offset):
    return struct.unpack_from('>I', data, offset)[0]


def put_word(data, offset, value):
    struct.pack_into('>I', data, offset, value)


def padded(data):
    return data + bytes(-len(data) % 4)


class Rco:
    def __init__(self, raw):
        self.raw = raw
        self.header = list(struct.unpack_from(HEADER, raw, 0))
        self.packed_size, size, self.longest_text = struct.unpack_from('>3I', raw, HEADER_SIZE)
        self.tree = bytearray(zlib.decompress(raw[TREE_AT:TREE_AT + self.packed_size]))
        assert len(self.tree) == size

    def start(self, section):
        """offset in the tree"""
        return self.header[section] - HEADER_SIZE

    def size(self, section):
        return self.header[section + 1]

    def nodes(self):
        """{offset of the node: offset of its parent} for the whole tree"""
        tree = self.tree
        result = {}
        waiting = [(0, None)]
        while waiting:
            node, parent = waiting.pop()
            result[node] = parent
            if get_word(tree, node + NEXT):
                waiting.append((node + get_word(tree, node + NEXT), parent))
            if get_word(tree, node + CHILDREN):
                waiting.append((node + get_word(tree, node + FIRST_CHILD), node))
        return result

    def label_at(self, position):
        """a label by its position in the list of labels"""
        start = self.start(LABELS) + position
        return bytes(self.tree[start:self.tree.index(b'\0', start)])

    def label(self, node):
        position = get_word(self.tree, node + LABEL)
        return b'' if position == NONE else self.label_at(position)

    def index(self, section):
        """the slots of one of the indexes"""
        start = self.start(section)
        return [get_word(self.tree, start + 4 * i) for i in range(self.size(section) // 4)]

    def check_index(self, section):
        """every node has to be found the way the PS3 looks for it; returns the slots"""
        slots = self.index(section)
        for i, position in enumerate(slots):
            if not position:
                continue
            label = self.label(position - HEADER_SIZE)
            slot = sum(label) % len(slots)
            while slot != i:
                assert slots[slot], ('there is a gap before', label)
                slot = (slot + 1) % len(slots)
        return slots


def free_slot(slots, label):
    """where the PS3 looks for a label: sum of its bytes modulo the number of slots, then the next ones"""
    slot = sum(label) % len(slots)
    while slots[slot]:
        slot = (slot + 1) % len(slots)
    return slot


# ---- writing a changed file ----

def rearrange(rco, tree, moved, indexes):
    """Corrects all positions after something was inserted into or taken out of the tree.
    tree = the new one, moved(offset) = where something is now, indexes = those to correct. Returns the new header"""
    old = rco.tree
    nodes = rco.nodes()
    header = rco.header[:]
    for i in TREE_POSITIONS:
        if header[i] != NONE:
            header[i] = moved(rco.start(i)) + HEADER_SIZE

    for node, parent in nodes.items():
        place = moved(node)
        if get_word(old, node + CHILDREN):
            put_word(tree, place + FIRST_CHILD, moved(node + get_word(old, node + FIRST_CHILD)) - place)
        if get_word(old, node + NEXT):
            put_word(tree, place + NEXT, moved(node + get_word(old, node + NEXT)) - place)
        if get_word(old, node + PREVIOUS):
            put_word(tree, place + PREVIOUS, place - moved(node - get_word(old, node + PREVIOUS)))
        if parent is not None:
            put_word(tree, place + PARENT, place - moved(parent))

    for link in object_links(rco, LINK_PICTURE):
        picture = get_word(old, link + 4) - HEADER_SIZE
        if picture in nodes:
            put_word(tree, moved(link) + 4, moved(picture) + HEADER_SIZE)

    for section in indexes:
        for i, position in enumerate(rco.index(section)):
            if position:
                put_word(tree, header[section] - HEADER_SIZE + 4 * i, moved(position - HEADER_SIZE) + HEADER_SIZE)
    return header


def object_links(rco, kind):
    """where the objects of the layout have a link of this kind"""
    start = rco.start(OBJECTS if rco.header[OBJECTS] != NONE else TEXT_INDEX)
    return [at for at in range(start, rco.start(TEXT_INDEX) - 4, 4) if get_word(rco.tree, at) == kind]


def add_label(tree, header, label):
    """appends a label; returns its position in the list"""
    position = header[LABELS + 1]
    end = header[LABELS] - HEADER_SIZE + position
    data = padded(label.encode() + b'\0')
    tree[end:end] = data
    header[LABELS + 1] += len(data)
    header[EVENTS] += len(data)
    return position


def join(header, tree, longest_text, rest):
    packed = zlib.compress(bytes(tree), 9)
    return struct.pack(HEADER, *header) + struct.pack('>3I', len(packed), len(tree), longest_text) + padded(packed) + rest


def save(rco, header, tree, more_pictures=b''):
    """returns the new file; texts and pictures are the old ones, with `more_pictures` at the end"""
    tree_size = len(padded(zlib.compress(bytes(tree), 9)))
    old_rest = (TREE_AT + rco.packed_size + 3) & ~3
    shift = TREE_AT + tree_size - old_rest
    header[TEXT_DATA] += shift
    header[PICTURE_DATA] += shift
    header[PICTURE_DATA + 1] += len(more_pictures)
    return join(header, tree, rco.longest_text, rco.raw[old_rest:] + more_pictures)


def main():
    with open(sys.argv[1], 'rb') as f:
        rco = Rco(f.read())
    depth = {None: -1}
    for node, parent in rco.nodes().items():
        depth[node] = depth[parent] + 1
        type_ = get_word(rco.tree, node)
        print(f'{node:6x} {type_:08x} ' + '  ' * depth[node] + (rco.label(node).decode() or '-'))


if __name__ == '__main__':
    main()
