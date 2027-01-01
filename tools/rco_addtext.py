"""Adds texts to an RCO, in every language it has.

usage: rco_addtext.py in.rco out.rco msg_label "Text"                 the same text in all languages
       rco_addtext.py in.rco out.rco --from full.rco msg_label...     copies these texts

Every language has a list of its texts in the tree (label, size, position), and a zlib block with the texts themselves
(UTF-16). The index has one hash table for each language; all languages need the same number of texts.
"""
import struct
import sys
import zlib
from typing import NamedTuple

from rco import (CHILDREN, EVENTS, FIRST_CHILD, HEADER_SIZE, LABELS, LINK_TEXT, MODEL_INDEX, MOTION_INDEX, NEXT, NONE,
                 OBJECT_INDEX, PICTURE_DATA, PICTURE_INDEX, SOUND_INDEX, TEXT_DATA, TEXT_INDEX, TEXTS, TREE_AT, Rco, add_label,
                 free_slot, get_word, join, object_links, padded, put_word, rearrange)

ENTRY = '>3I'  # position of the label, size of the text, its position in the block
ENTRY_SIZE = 12
ENGLISH = 1    # number of the language


class Language(NamedTuple):
    entries: int  # offset in the tree; the word before it is the number of texts
    number: int
    count: int


def languages(rco):
    tree = rco.tree
    root = rco.start(TEXTS)
    node = root + get_word(tree, root + FIRST_CHILD)
    result = []
    for _ in range(get_word(tree, root + CHILDREN)):
        start = node + get_word(tree, node + 8)
        number, format_, count = struct.unpack_from('>HHI', tree, start)
        assert format_ == 1
        result.append(Language(start + 8, number, count))
        node += get_word(tree, node + NEXT)
    return result


def read_blocks(rco):
    """[(language and format, texts)]. The header of a block: language and format, distance to the next one, packed size,
    size"""
    result = []
    at = rco.header[TEXT_DATA]
    while True:
        language, distance, packed_size, size = struct.unpack_from('>4I', rco.raw, at)
        data = zlib.decompress(rco.raw[at + 16:at + 16 + packed_size]) if packed_size else b''
        assert len(data) == size
        result.append((language, bytearray(data)))
        if not distance:
            return result
        at += distance


def by_language(blocks):
    return {language >> 16: data for language, data in blocks}


def read_entries(rco, language):
    return [struct.unpack_from(ENTRY, rco.tree, language.entries + ENTRY_SIZE * i) for i in range(language.count)]


def texts(raw):
    """{language: {label: raw UTF-16 text}}"""
    rco = Rco(raw)
    blocks = by_language(read_blocks(rco))
    result = {}
    for language in languages(rco):
        block = blocks[language.number]
        result[language.number] = {rco.label_at(label).decode(): bytes(block[at:at + size])
                                   for label, size, at in read_entries(rco, language)}
    return result


def check(rco, its_languages):
    """only files of the form that we know how to change"""
    header = rco.header
    count = its_languages[0].count
    assert all(language.count == count for language in its_languages)
    assert sorted(language.number for language in its_languages) == list(range(len(its_languages)))
    assert rco.size(TEXT_INDEX) == 4 * count * len(its_languages)
    assert all(header[section] == NONE for section in (SOUND_INDEX, MODEL_INDEX, MOTION_INDEX))
    assert header[TEXT_INDEX] < header[PICTURE_INDEX] < header[OBJECT_INDEX] < header[LABELS] < header[EVENTS]


def write_language(tree, header, entries_at, number, entries):
    """the list of texts of one language and its part of the index"""
    labels = header[LABELS] - HEADER_SIZE
    slots = [0] * len(entries)
    put_word(tree, entries_at - 4, len(entries))
    for i, entry in enumerate(entries):
        place = entries_at + ENTRY_SIZE * i
        struct.pack_into(ENTRY, tree, place, *entry)
        start = labels + entry[0]
        slots[free_slot(slots, tree[start:tree.index(b'\0', start)])] = place + HEADER_SIZE
    index = header[TEXT_INDEX] - HEADER_SIZE + 4 * len(entries) * number
    struct.pack_into(f'>{len(slots)}I', tree, index, *slots)


def save(rco, header, tree, blocks, longest_text=0):
    """returns the new file with these texts"""
    data = b''
    for i, (language, block) in enumerate(blocks):
        packed = zlib.compress(bytes(block), 9)
        distance = 0 if i == len(blocks) - 1 else 16 + len(padded(packed))
        data += struct.pack('>4I', language, distance, len(packed), len(block)) + padded(packed)
        longest_text = max(longest_text, len(block))
    header[TEXT_DATA] = TREE_AT + len(padded(zlib.compress(bytes(tree), 9)))
    header[TEXT_DATA + 1] = len(data)
    header[PICTURE_DATA] = header[TEXT_DATA] + len(data)
    return join(header, tree, longest_text, data + rco.raw[rco.header[PICTURE_DATA]:])


def add(raw, new):
    """new = {label: text} or {label: {language: raw UTF-16 text}}; returns (new rco, number of the first added text)"""
    rco = Rco(raw)
    its_languages = languages(rco)
    check(rco, its_languages)
    assert new
    count = its_languages[0].count
    index_end = rco.start(TEXT_INDEX) + rco.size(TEXT_INDEX)

    # what grows: every language's list, and the index. [(place, size)]
    growth = [(language.entries + ENTRY_SIZE * count, ENTRY_SIZE * len(new)) for language in its_languages]
    growth.append((index_end, 4 * len(new) * len(its_languages)))
    growth.sort()

    def moved(offset):
        return offset + sum(size for place, size in growth if offset >= place)

    tree = bytearray()
    done = 0
    for place, size in growth:
        tree += rco.tree[done:place] + bytes(size)
        done = place
    tree += rco.tree[done:]
    header = rearrange(rco, tree, moved, (PICTURE_INDEX, OBJECT_INDEX))
    header[TEXT_INDEX + 1] += 4 * len(new) * len(its_languages)
    labels = {name: add_label(tree, header, name) for name in new}

    blocks = read_blocks(rco)
    block_of = by_language(blocks)
    for language in its_languages:
        block = block_of[language.number]
        entries = read_entries(rco, language)
        for name, text in new.items():
            data = text.encode('utf-16-be') + b'\0\0' if isinstance(text, str) else text[language.number]
            block += bytes(-len(block) % 4)
            entries.append((labels[name], len(data), len(block)))
            block += data
        block += bytes(-len(block) % 4)
        write_language(tree, header, moved(language.entries), language.number, entries)
    result = save(rco, header, tree, blocks, rco.longest_text)

    before, after = texts(raw), texts(result)
    for number in after:
        assert set(new) <= set(after[number])
        assert all(after[number][name] == text for name, text in before[number].items())
    return result, count


def remove(raw, names):
    """takes texts out, in every language; returns (new rco, removed names).
    Only for layouts whose objects do not name texts by number"""
    removed = [name for name in texts(raw)[ENGLISH] if name in names]
    if not removed:
        return raw, []
    rco = Rco(raw)
    its_languages = languages(rco)
    check(rco, its_languages)
    assert not object_links(rco, LINK_TEXT), 'the layout names texts by number'
    left = its_languages[0].count - len(removed)
    assert left

    # what goes: the end of every language's list, and of the index. [(place, size)]
    cuts = [(language.entries + ENTRY_SIZE * left, ENTRY_SIZE * len(removed)) for language in its_languages]
    cuts.append((rco.start(TEXT_INDEX) + 4 * left * len(its_languages), 4 * len(removed) * len(its_languages)))
    cuts.sort()

    def moved(offset):
        return offset - sum(size for place, size in cuts if offset >= place + size)

    tree = bytearray()
    done = 0
    for place, size in cuts:
        tree += rco.tree[done:place]
        done = place + size
    tree += rco.tree[done:]
    header = rearrange(rco, tree, moved, (PICTURE_INDEX, OBJECT_INDEX))
    header[TEXT_INDEX + 1] = 4 * left * len(its_languages)

    blocks = read_blocks(rco)
    block_of = by_language(blocks)
    for language in its_languages:
        old_block = block_of[language.number]
        block = bytearray()
        entries = []
        for label, size, at in read_entries(rco, language):
            if rco.label_at(label).decode() in names:
                continue
            block += bytes(-len(block) % 4)
            entries.append((label, size, len(block)))
            block += old_block[at:at + size]
        assert len(entries) == left
        write_language(tree, header, moved(language.entries), language.number, entries)
        old_block[:] = padded(block)
    result = save(rco, header, tree, blocks)

    before, after = texts(raw), texts(result)
    assert len(before) == len(after)
    for number in before:
        assert after[number] == {name: text for name, text in before[number].items() if name not in names}
    return result, removed


def copy(raw, full, wanted):
    """takes texts over from another rco; returns (new rco, copied names, names found nowhere)"""
    have, source = texts(raw), texts(full)
    missing = [name for name in sorted(wanted) if name not in have[ENGLISH]]
    copied = [name for name in missing if name in source[ENGLISH]]
    nowhere = [name for name in missing if name not in source[ENGLISH]]
    if copied:
        raw, _ = add(raw, {name: {number: source[number][name] for number in have} for name in copied})
    return raw, copied, nowhere


def main():
    source, target = sys.argv[1:3]
    with open(source, 'rb') as f:
        raw = f.read()
    if sys.argv[3] == '--from':
        with open(sys.argv[4], 'rb') as f:
            raw, copied, nowhere = copy(raw, f.read(), sys.argv[5:])
        print(len(copied), 'texts copied, not available:', nowhere)
    else:
        raw, number = add(raw, {sys.argv[3]: sys.argv[4]})
        print('text', number)
    with open(target, 'wb') as f:
        f.write(raw)
    print('size', len(raw))


if __name__ == '__main__':
    main()
