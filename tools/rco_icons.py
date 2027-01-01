"""Copies named pictures from one RCO (explore_plugin_full.rco of the custom firmware) into another that lacks them.

usage: rco_icons.py in.rco full.rco out.rco tex_name...
"""
import sys
import zlib
from typing import NamedTuple

import rco_addimg
from rco import CONTENT, PICTURE_DATA, PICTURE_TYPE, Rco, get_word


class Picture(NamedTuple):
    format: int
    packed: bytes
    size: int


def pictures(raw):
    """{name: Picture}"""
    rco = Rco(raw)
    result = {}
    for node in rco.nodes():
        name = rco.label(node).decode()
        if rco.tree[node] != PICTURE_TYPE or not name:
            continue
        start = rco.header[PICTURE_DATA] + get_word(rco.tree, node + rco_addimg.POSITION)
        end = start + get_word(rco.tree, node + rco_addimg.PACKED_SIZE)
        result[name] = Picture(get_word(rco.tree, node + CONTENT), raw[start:end],
                               get_word(rco.tree, node + rco_addimg.SIZE))
    return result


def add(raw, full, wanted):
    """returns (new rco, copied names, names found nowhere)"""
    have, source = pictures(raw), pictures(full)
    copied, missing = [], []
    for name in sorted(wanted):
        if name in have:
            continue
        if name not in source or source[name].format != rco_addimg.FORMAT_GIM:
            missing.append(name)
            continue
        data = zlib.decompress(source[name].packed)
        assert len(data) == source[name].size
        raw = rco_addimg.add(raw, name, data)
        copied.append(name)
    now = pictures(raw)
    assert all(now[name] == have[name] for name in have)
    return raw, copied, missing


def main():
    source, full, target = sys.argv[1:4]
    with open(source, 'rb') as f, open(full, 'rb') as g:
        result, copied, missing = add(f.read(), g.read(), sys.argv[4:])
    with open(target, 'wb') as f:
        f.write(result)
    print(len(copied), 'icons copied, size', len(result), 'not available:', missing)


if __name__ == '__main__':
    main()
