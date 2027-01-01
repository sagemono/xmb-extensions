"""Adds a list (one column of the XMB) to page_xmb/xmenu of xmb_plugin_normal.rco.

usage: rco_addlist.py in.rco out.rco list_custom
"""
import sys

from rco import (CHILDREN, HEADER_SIZE, LABEL, LABELS, LINK_NOTHING, LINK_PICTURE, LINK_TEXT, NEXT, NONE, OBJECT_INDEX, PARENT,
                 PICTURE_INDEX, PREVIOUS, TEXT_INDEX, Rco, add_label, free_slot, get_word, put_word, rearrange, save)

LIST_SIZE = 0x3C          # of a list_... node
MENU_COUNT = 0x80         # offset in xmenu: number of its lists, once more
LIST_PICTURE = 0x2C       # offsets in a list_... node of the in-game layout: link to its picture ...
LIST_TEXT = 0x34          # ... and to its name


def add(raw, name):
    """a new column, like the last one"""
    return clone(raw, name, None, 'xmenu')


def clone(raw, name, source, parent):
    """adds a copy of the node `source` (None: of the last child) as the last child of `parent`"""
    rco = Rco(raw)
    old = rco.tree
    nodes = rco.nodes()
    by_label = {rco.label(node): node for node in nodes}
    parent_node = by_label[parent.encode()]
    children = sorted(node for node, its_parent in nodes.items() if its_parent == parent_node)
    last = children[-1]
    source_node = last if source is None else by_label[source.encode()]

    assert name.encode() not in by_label
    assert get_word(old, parent_node + CHILDREN) == len(children)
    assert parent != 'xmenu' or get_word(old, parent_node + MENU_COUNT) == len(children)
    assert get_word(old, last + NEXT) == 0 and get_word(old, last + CHILDREN) == 0
    assert get_word(old, source_node + CHILDREN) == 0

    def end_of(node):
        return min([other for other in nodes if other > node] + [rco.start(LABELS)])

    size = end_of(source_node) - source_node
    assert source is not None or size == LIST_SIZE
    place = end_of(last)

    def moved(offset):
        return offset + size if offset >= place else offset

    tree = old[:place] + old[source_node:source_node + size] + old[place:]
    header = rearrange(rco, tree, moved, (TEXT_INDEX, PICTURE_INDEX, OBJECT_INDEX))

    put_word(tree, last + NEXT, place - last)
    put_word(tree, place + NEXT, 0)
    put_word(tree, place + PREVIOUS, place - last)
    put_word(tree, place + PARENT, place - parent_node)
    put_word(tree, parent_node + CHILDREN, len(children) + 1)
    if parent == 'xmenu':
        put_word(tree, parent_node + MENU_COUNT, len(children) + 1)
    put_word(tree, place + LABEL, add_label(tree, header, name))

    slot = free_slot(rco.check_index(OBJECT_INDEX), name.encode())
    put_word(tree, header[OBJECT_INDEX] - HEADER_SIZE + 4 * slot, place + HEADER_SIZE)

    result = save(rco, header, tree)
    for index in (PICTURE_INDEX, OBJECT_INDEX):
        Rco(result).check_index(index)
    return result


def set_look(raw, name, picture, text=None):
    """In the in-game layout a column's picture and name are in its node. text = number of the text, None for no name"""
    rco = Rco(raw)
    tree = rco.tree
    by_label = {rco.label(node): node for node in rco.nodes()}
    node = by_label[name.encode()]
    assert get_word(tree, node + LIST_PICTURE) == LINK_PICTURE and get_word(tree, node + LIST_TEXT) == LINK_TEXT
    put_word(tree, node + LIST_PICTURE + 4, by_label[picture.encode()] + HEADER_SIZE)
    put_word(tree, node + LIST_TEXT, LINK_NOTHING if text is None else LINK_TEXT)
    put_word(tree, node + LIST_TEXT + 4, NONE if text is None else text)
    return save(rco, rco.header, tree)


def main():
    source, target, name = sys.argv[1:4]
    with open(source, 'rb') as f:
        raw = f.read()
    result = add(raw, name)
    with open(target, 'wb') as f:
        f.write(result)
    print('size', len(raw), '->', len(result))


if __name__ == '__main__':
    main()
