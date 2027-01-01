#!/usr/bin/env python3
"""Gives every language of an RCO the same texts.

usage: rco_level.py in.rco out.rco [wrong_label=right_label ...]

The PS3 finds a text at (number of the language * number of texts). One language with a text more moves the index of all
languages after it, and their last texts come out of the neighbour's table: in Evilnat's 4.93 xai_plugin.rco, English (UK)
shows "k with eid_root_key" instead of "Backup created in ...". Texts that not every language has are taken out and named.
"""
import sys

from rco import TEXT_INDEX, Rco
from rco_addtext import ENGLISH, ENTRY_SIZE, languages, read_blocks, read_entries, save, texts, write_language


def level(raw, renamed=None):
    """renamed = {wrong label: right label}; returns (new rco, number of texts, labels taken out)"""
    renamed = renamed or {}
    rco = Rco(raw)
    its_languages = languages(rco)
    assert sorted(language.number for language in its_languages) == list(range(len(its_languages)))
    assert rco.size(TEXT_INDEX) == 4 * sum(language.count for language in its_languages)

    # {language: [(label, its position, size, position of the text)]}
    entries = {}
    positions = {}
    for language in its_languages:
        entries[language.number] = []
        for position, size, at in read_entries(rco, language):
            label = rco.label_at(position).decode()
            positions[label] = position
            entries[language.number].append((label, position, size, at))
    for number, its_entries in entries.items():
        present = {entry[0] for entry in its_entries}
        for i, (label, position, size, at) in enumerate(its_entries):
            right = renamed.get(label)
            if right and right not in present:
                its_entries[i] = (right, positions[right], size, at)
                present = {entry[0] for entry in its_entries}

    present = [{entry[0] for entry in its_entries} for its_entries in entries.values()]
    everywhere = set.intersection(*present)
    removed = set.union(*present) - everywhere
    for number in entries:
        entries[number] = [entry for entry in entries[number] if entry[0] in everywhere]
    order = [entry[0] for entry in entries[ENGLISH]]
    assert all([entry[0] for entry in its_entries] == order for its_entries in entries.values()), \
        'the languages have their texts in a different order'

    # the lists keep their places; what is free at their ends is cleared
    header = rco.header[:]
    header[TEXT_INDEX + 1] = 4 * len(order) * len(its_languages)
    for language in its_languages:
        end = language.entries + ENTRY_SIZE * language.count
        rco.tree[language.entries:end] = bytes(end - language.entries)
        write_language(rco.tree, header, language.entries, language.number,
                       [entry[1:] for entry in entries[language.number]])
    result = save(rco, header, rco.tree, read_blocks(rco), rco.longest_text)

    before, after = texts(raw), texts(result)
    wrong = {right: label for label, right in renamed.items()}
    for number in before:
        assert set(after[number]) == everywhere
        for label, text in after[number].items():
            assert text == before[number].get(label, before[number].get(wrong.get(label)))
    return result, len(order), removed


def main():
    source, target = sys.argv[1:3]
    with open(source, 'rb') as f:
        result, count, removed = level(f.read(), dict(pair.split('=') for pair in sys.argv[3:]))
    with open(target, 'wb') as f:
        f.write(result)
    print(count, 'texts in every language, taken out:', ', '.join(sorted(removed)) or 'none')


if __name__ == '__main__':
    main()
