"""Adds a picture (PNG, made 128x128) to an RCO.

usage: rco_addimg.py in.rco out.rco tex_custom icon.png
"""
import io
import struct
import sys
import zlib

from rco import (CHILDREN, CONTENT, HEADER_SIZE, LABEL, NEXT, OBJECT_INDEX, PICTURE_DATA, PICTURE_INDEX,
                 PICTURE_TYPE, PICTURES, TEXT_INDEX, Rco, add_label, free_slot, get_word, padded, put_word, rearrange, save)

SIDE = 128
NODE_SIZE = 0x3C
FORMAT_GIM = 0x50001  # a GIM picture, zlib packed

# offsets in a picture's node
PACKED_SIZE = 0x2C
POSITION = 0x30
SIZE = 0x38

GIM_HEADER_SIZE = 0x80
# 128x128, 4 bytes for each point (RGBA), rows one after the other
GIM_HEADER = bytes.fromhex(
    '2e47494d312e30300050535000000000'
    '00020000000100700000001000000010'
    '00030000000100600000001000000010'
    '00040000000100500001005000000010'
    '00300000000300000080008000200010'
    '00010002000000000000003000000040'
    '00010040000000000001000100030001'
    '00000040000000000000000000000000')
DDS_HEADER_SIZE = 128


def open_picture(path):
    from PIL import Image
    picture = Image.open(path).convert('RGBA')
    return picture if picture.size == (SIDE, SIDE) else picture.resize((SIDE, SIDE), Image.LANCZOS)


def gim(path):
    """a PNG in the format of xmb_plugin_normal.rco"""
    return GIM_HEADER + open_picture(path).tobytes()


def gim_like(raw, name, path):
    """a PNG in the format of the in-game layout (DXT5), with the header of its picture `name`. Needs Pillow 11.2 or newer"""
    rco = Rco(raw)
    node = next(node for node in rco.nodes() if rco.tree[node] == PICTURE_TYPE and rco.label(node) == name.encode())
    start = rco.header[PICTURE_DATA] + get_word(rco.tree, node + POSITION)
    example = zlib.decompress(raw[start:start + get_word(rco.tree, node + PACKED_SIZE)])
    assert len(example) == GIM_HEADER_SIZE + SIDE * SIDE

    dds = io.BytesIO()
    open_picture(path).save(dds, 'DDS', pixel_format='DXT5')
    points = dds.getvalue()[DDS_HEADER_SIZE:]
    assert len(points) == SIDE * SIDE
    return example[:GIM_HEADER_SIZE] + points


def add(raw, name, picture):
    """picture = the GIM data"""
    rco = Rco(raw)
    old = rco.tree
    root = rco.start(PICTURES)
    pictures = sorted(node for node, parent in rco.nodes().items() if parent == root)
    last = pictures[-1]
    slots = len(rco.check_index(PICTURE_INDEX))
    index_end = rco.start(PICTURE_INDEX) + rco.size(PICTURE_INDEX)

    assert get_word(old, root + CHILDREN) == len(pictures) and get_word(old, last + NEXT) == 0
    assert rco.header[PICTURE_DATA] + rco.size(PICTURE_DATA) == len(raw)  # the pictures are the last section
    assert rco.start(OBJECT_INDEX) == index_end and slots >= len(pictures)

    # two places grow: the new node behind the last picture and, if the index is full, one more slot
    place = last + NODE_SIZE
    more = 4 if slots == len(pictures) else 0

    def moved(offset):
        return offset + (NODE_SIZE if offset >= place else 0) + (more if offset >= index_end else 0)

    packed = zlib.compress(picture, 9)
    node = struct.pack('>HH7IIIHHIIII', PICTURE_TYPE << 8 | 1, 0, 0, CONTENT, 0, 0, 0, NODE_SIZE, place - root, 0, 0,
                       FORMAT_GIM >> 16, FORMAT_GIM & 0xFFFF, len(packed), rco.size(PICTURE_DATA), 1, len(picture))
    assert len(node) == NODE_SIZE
    tree = old[:place] + node + old[place:index_end] + bytes(more) + old[index_end:]
    header = rearrange(rco, tree, moved, (TEXT_INDEX, OBJECT_INDEX))
    header[PICTURE_INDEX + 1] += more
    put_word(tree, last + NEXT, NODE_SIZE)
    put_word(tree, root + CHILDREN, len(pictures) + 1)
    put_word(tree, place + LABEL, add_label(tree, header, name))

    index = [0] * (slots + more // 4)
    for picture_node in pictures:
        index[free_slot(index, rco.label(picture_node))] = picture_node + HEADER_SIZE
    index[free_slot(index, name.encode())] = place + HEADER_SIZE
    for i, position in enumerate(index):
        put_word(tree, header[PICTURE_INDEX] - HEADER_SIZE + 4 * i, position)

    result = save(rco, header, tree, padded(packed))
    for section in (PICTURE_INDEX, OBJECT_INDEX):
        Rco(result).check_index(section)
    return result


def main():
    source, target, name, png = sys.argv[1:5]
    with open(source, 'rb') as f:
        raw = f.read()
    result = add(raw, name, gim(png))
    with open(target, 'wb') as f:
        f.write(result)
    print(len(raw), '->', len(result))


if __name__ == '__main__':
    main()
