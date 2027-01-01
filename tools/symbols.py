#!/usr/bin/env python3
"""Draws sheets of the PS3's private characters: buttons, logos, emoji and other symbols that can be used in any text.

usage: symbols.py DEV_FLASH OUTDIR [other imagefont.bin to compare]

imagefont.bin: u16 0x0100, u16 number of characters, u32 position of the list.
In the list, 16 bytes each: u32 position, u16 packed size, u16 size, u16 character, u16 width, u16 height, u16 flag.
A character (zlib): u16 number of colours, u8 4, u8 number of pictures, u16 time; for each picture u32 position, u16 packed
size, u16 time, u32 unknown; then the colours (RGBA). A picture (zlib) is the number of a colour for each point.
"""
import os
import struct
import sys
import zlib

from PIL import Image, ImageDraw, ImageFont

PRIVATE_USE = range(0xE000, 0xF900)
FIRST_ICON = 0xF880  # buttons, logos, status icons from here on
WIDE = 40            # points; what is wider gets a sheet of its own
TEXT_FONTS = (
    ('SCE-PS3-SR-R-EXT.TTF', 'EXT font'),
    ('SCE-PS3-DH-R-CGB.TTF', 'Chinese font'),
)

MONOSPACE_FONTS = ('DejaVuSansMono.ttf', 'LiberationMono-Regular.ttf', 'NotoSansMono-Regular.ttf', 'NotoSansMono[wght].ttf',
                   'AdwaitaMono-Regular.ttf')
BACKGROUND = (38, 42, 52)
CELL = (56, 61, 74)
LABEL = (190, 196, 208)
HIGHLIGHT = (255, 196, 92)
WHITE = (255, 255, 255)


def read(path):
    with open(path, 'rb') as f:
        return f.read()


def imagefont(path):
    """{character: [pictures]}"""
    data = read(path)
    _, count, list_at = struct.unpack_from('>HHI', data)
    result = {}
    for i in range(count):
        at, packed_size, _, character, width, height, _ = struct.unpack_from('>IHHHHHH', data, list_at + 16 * i)
        entry = zlib.decompress(data[at:at + packed_size])
        colour_count, _, picture_count = struct.unpack_from('>HBB', entry)
        palette = entry[6 + 12 * picture_count:]
        assert len(palette) == 4 * colour_count, hex(character)
        colours = [palette[4 * n:4 * n + 4] for n in range(colour_count)]
        pictures = []
        for n in range(picture_count):
            at, packed_size = struct.unpack_from('>IH', entry, 6 + 12 * n)
            points = zlib.decompress(data[at:at + packed_size])
            assert len(points) == width * height
            pictures.append(Image.frombytes('RGBA', (width, height), b''.join(colours[point] for point in points)))
        result[character] = pictures
    return result


def private_characters(path):
    """those of a TrueType font, from its cmap table (format 4)"""
    data = read(path)

    def u16(at):
        return struct.unpack_from('>H', data, at)[0]

    def u32(at):
        return struct.unpack_from('>I', data, at)[0]

    tables = {data[at:at + 4]: u32(at + 8) for at in range(12, 12 + 16 * u16(4), 16)}
    cmap = tables[b'cmap']
    result = set()
    for i in range(u16(cmap + 2)):
        platform = u16(cmap + 4 + 8 * i)
        table = cmap + u32(cmap + 8 + 8 * i)
        if platform == 1 or u16(table) != 4:
            continue
        size = u16(table + 6)  # of each of the four lists that follow, in bytes
        for at in range(table + 14, table + 14 + size, 2):
            last, first, delta = u16(at), u16(at + size + 2), u16(at + 2 * size + 2)
            offset_at = at + 3 * size + 2
            offset = u16(offset_at)
            for character in range(max(first, PRIVATE_USE.start), min(last, PRIVATE_USE.stop - 1) + 1):
                if offset:
                    glyph = u16(offset_at + offset + 2 * (character - first))
                else:
                    glyph = (character + delta) & 0xFFFF
                if glyph:
                    result.add(character)
    return sorted(result)


def find_label_font():
    for folder, _, names in os.walk('/usr/share/fonts'):
        for name in names:
            if name in MONOSPACE_FONTS:
                return os.path.join(folder, name)
    return None


def draw_sheet(path, title, cells, columns, width, height):
    """cells = [(label, picture, highlighted)], width and height of one cell"""
    font_path = find_label_font()

    def font(size):
        return ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)

    rows = -(-len(cells) // columns)
    image = Image.new('RGB', (columns * width + 20, 60 + rows * (height + 22) + 10), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw.text((14, 16), title, font=font(20), fill=WHITE)
    for i, (label, picture, highlighted) in enumerate(cells):
        x = 10 + i % columns * width
        y = 60 + i // columns * (height + 22)
        draw.rectangle((x + 2, y + 2, x + width - 3, y + height + 17), fill=CELL)
        image.paste(picture, (x + (width - picture.width) // 2, y + 3 + (height - picture.height) // 2), picture)
        draw.text((x + width // 2, y + height + 9), label, font=font(12), fill=HIGHLIGHT if highlighted else LABEL,
                  anchor='mm')
    image.save(path)
    print(path, image.size, len(cells))


def picture_cells(symbols, other, characters, scale):
    """a cell for each picture, enlarged if it fits; highlighted if the other file does not have it"""
    cells = []
    for character in characters:
        pictures = symbols[character]
        for i, picture in enumerate(pictures):
            label = f'{character:X}' + (f' {i + 1}/{len(pictures)}' if len(pictures) > 1 else '')
            if picture.height * scale <= 56:
                picture = picture.resize((picture.width * scale, picture.height * scale), Image.LANCZOS)
            cells.append((label, picture, character not in other))
    return cells


def font_cells(path):
    font = ImageFont.truetype(path, 34)
    cells = []
    for character in private_characters(path):
        picture = Image.new('RGBA', (60, 52), (255, 255, 255, 0))
        left, top, right, bottom = font.getbbox(chr(character))
        ImageDraw.Draw(picture).text((30 - (left + right) / 2, 26 - (top + bottom) / 2), chr(character), font=font,
                                     fill=(255, 255, 255, 255))
        cells.append((f'{character:X}', picture, False))
    return cells


def main():
    flash, out = sys.argv[1:3]
    symbols = imagefont(flash + '/vsh/resource/imagefont.bin')
    other = imagefont(sys.argv[3]) if len(sys.argv) > 3 else symbols
    note = '   orange code = not in the retail file' if other is not symbols else ''

    icons = [character for character in sorted(symbols) if character >= FIRST_ICON]
    emoji = [character for character in sorted(symbols) if character < FIRST_ICON]
    wide = [character for character in emoji if symbols[character][0].width > WIDE]
    emoji = [character for character in emoji if character not in wide]
    draw_sheet(out + '/1_buttons_and_icons.png', f'imagefont.bin U+F880-F8BF: buttons, logos, status icons{note}',
               picture_cells(symbols, other, icons, 1), 8, 160, 44)
    draw_sheet(out + '/2_emoji.png', f'imagefont.bin U+F400-F6F5: small pictures{note}',
               picture_cells(symbols, other, emoji, 2), 16, 74, 56)
    if wide:
        draw_sheet(out + '/3_wide.png', f'imagefont.bin: wide pictures{note}',
                   picture_cells(symbols, other, wide, 1), 8, 136, 38)
    for number, (file, name) in enumerate(TEXT_FONTS, 4):
        short = file.removeprefix('SCE-PS3-').removesuffix('.TTF')
        draw_sheet(f'{out}/{number}_{short}.png', f'{file}: private characters in the {name}',
                   font_cells(f'{flash}/data/font/{file}'), 24, 66, 54)
    print(len(symbols), 'pictures;', sum(len(pictures) > 1 for pictures in symbols.values()), 'animated;',
          len(set(symbols) - set(other)), 'not in the other file')


if __name__ == '__main__':
    main()
