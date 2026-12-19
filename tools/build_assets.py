#!/usr/bin/env python3
"""Generate the isolated WOTGP Unicode font atlas and simple DDS surfaces.

Build-only dependency: Pillow. The generated game assets need no Python packages.
"""
import argparse
import hashlib
import math
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'resources'
RANGES = ((0x20, 0x7E), (0xA0, 0xFF), (0x400, 0x45F),
          (0x2010, 0x2027), (0x20AC, 0x20AC), (0x2116, 0x2116))


def dds(image):
    width, height = image.size
    fields = [124, 0x100F, height, width, width * 4, 0, 0] + [0] * 11
    fields += [32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000]
    fields += [0x1000, 0, 0, 0, 0]
    return b'DDS ' + struct.pack('<31I', *fields) + image.tobytes('raw', 'BGRA')


def solid(path, size, colour):
    image = Image.new('RGBA', (size, size), colour)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dds(image))


def build_font(source):
    source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    font = ImageFont.truetype(str(source), 17, layout_engine=ImageFont.Layout.BASIC)
    characters = [chr(code) for first, last in RANGES for code in range(first, last + 1)]
    boxes = [font.getbbox(char, anchor='ls') for char in characters]
    baseline = 1 - min(box[1] for box in boxes)
    height = max(24, baseline + max(box[3] for box in boxes) + 1)
    placements, x, y, row = [], 2, 2, height + 2
    for char, box in zip(characters, boxes):
        left = max(0, -box[0])
        advance = max(1, math.ceil(font.getlength(char)), box[2] + left)
        if x + advance + 2 > 1024:
            x, y = 2, y + row
        placements.append((char, x, y, advance, left))
        x += advance + 2
    atlas_height = 1 << (y + height + 1).bit_length()
    image = Image.new('RGBA', (1024, atlas_height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    for char, x, y, width, left in placements:
        draw.text((x + left, y + baseline), char, font=font, anchor='ls',
                  fill=(255, 255, 255, 255))

    root = ET.Element('root')
    root.append(ET.Comment('WOTGP atlas; DejaVu Sans SHA256 ' + source_hash))
    creation = ET.SubElement(root, 'creation')
    for key, value in [('sourceFont', 'DejaVu Sans'), ('sourceFontSize', '-17'),
                       ('effectsMargin', '0'), ('textureMargin', '0'),
                       ('dropShadow', 'false')]:
        ET.SubElement(creation, key).text = value
    # Explicit Unicode ranges avoid code-page-dependent startChar/endChar.
    for first, last in RANGES:
        ET.SubElement(creation, 'unicodeRange').text = 'U+%04X-U+%04X' % (first, last)
    generated = ET.SubElement(root, 'generated')
    values = [('map', 'system/fonts/wotgp/settings.dds'),
              ('mapDimensions', '1024 %s' % atlas_height), ('height', str(height)),
              ('maxWidth', str(max(place[3] for place in placements))),
              ('uvs', ''.join('%04x%04x' % (x, y - 1) for char, x, y, width, left in placements)),
              ('widths', ''.join('%04x' % width for char, x, y, width, left in placements))]
    for key, value in values:
        ET.SubElement(generated, key).text = value
    ET.indent(root)
    destination = OUTPUT / 'system' / 'fonts' / 'wotgp'
    destination.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(destination / 'settings.font', encoding='utf-8', xml_declaration=True)
    (destination / 'settings.dds').write_bytes(dds(image))
    (destination / 'LICENSE-DejaVu.txt').write_bytes(
        (ROOT / 'assets' / 'LICENSE-DejaVu.txt').read_bytes())
    print('font: %s glyphs, 1024x%s, line height %s, source sha256 %s' %
          (len(characters), atlas_height, height, source_hash))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path,
        default=Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'))
    args = parser.parse_args()
    build_font(args.source)
    solid(OUTPUT / 'gui' / 'maps' / 'wotgp' / 'panel.dds', 8, (12, 18, 26, 238))
    solid(OUTPUT / 'gui' / 'maps' / 'wotgp' / 'selection.dds', 8, (45, 90, 140, 255))
    print('DDS surfaces: panel.dds, selection.dds')


if __name__ == '__main__':
    main()
