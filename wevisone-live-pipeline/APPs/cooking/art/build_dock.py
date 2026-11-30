"""Build original green pixel icons with four-frame, transparent RGBA atlases.

No image library, downloaded artwork, fonts, or source images are needed.
Run from any directory; outputs stay in glasses/src/assets/dock.
"""
import json
from pathlib import Path
import struct
import zlib

OUT = Path(__file__).resolve().parents[1] / 'glasses/src/assets/dock'
FRAME_WIDTH, FRAME_HEIGHT, FRAMES = 32, 24, 4


class Pixels:
    def __init__(self):
        self.pixels = bytearray(FRAME_WIDTH * FRAMES * FRAME_HEIGHT * 4)
        self.frame = 0

    def rect(self, x, y, width, height, green=212):
        # The artwork uses an even 64x48 coordinate grid; rasterize directly at
        # the native 32x24 display size to avoid four oversized resident atlases.
        x, y, width, height = (value // 2 for value in (x, y, width, height))
        for py in range(max(0, y), min(FRAME_HEIGHT, y + height)):
            for px in range(max(0, x), min(FRAME_WIDTH, x + width)):
                offset = (py * FRAME_WIDTH * FRAMES + self.frame * FRAME_WIDTH + px) * 4
                self.pixels[offset:offset + 4] = bytes((0, green, 0, 255))

    def png(self):
        width = FRAME_WIDTH * FRAMES
        raw = b''.join(b'\0' + self.pixels[y * width * 4:(y + 1) * width * 4] for y in range(FRAME_HEIGHT))
        def chunk(name, data):
            return struct.pack('!I', len(data)) + name + data + struct.pack('!I', zlib.crc32(name + data))
        return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', width, FRAME_HEIGHT, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')


def cut(p, frame):
    p.rect(4, 30, 52, 12, 84); p.rect(6, 28, 48, 4, 170)
    p.rect(6, 40, 48, 2, 132); p.rect(52, 34, 8, 4, 132)
    for x, y in [(14, 32), (22, 34), (30, 32)]:
        p.rect(x, y, 4, 4, 230)
    knife_y = [10, 14, 20, 14][frame]
    p.rect(30, knife_y, 18, 8, 160); p.rect(28, knife_y + 6, 20, 2, 255)
    p.rect(48, knife_y, 12, 4, 106); p.rect(46, knife_y + 2, 4, 4, 210)
    if frame == 2:
        p.rect(22, 24, 2, 4, 210); p.rect(50, 26, 4, 2, 170)


def fry(p, frame):
    p.rect(4, 28, 42, 4, 230); p.rect(8, 32, 36, 6, 128)
    p.rect(12, 38, 28, 4, 92); p.rect(46, 28, 14, 4, 180)
    p.rect(56, 26, 4, 8, 140)
    p.rect(14 + (frame % 2) * 2, 24, 8, 4, 220); p.rect(28, 24, 10, 4, 150)
    for x, phase in [(16, frame), (32, (frame + 2) % 4)]:
        y = 20 - phase * 4
        p.rect(x, y, 2, 4, 100 + phase * 28)
        p.rect(x + 2, y - 4, 2, 4, 150)


def season(p, frame):
    p.rect(12, 8, 14, 4, 222); p.rect(14, 12, 10, 6, 128)
    p.rect(10, 18, 20, 24, 116); p.rect(12, 18, 16, 2, 220)
    p.rect(14, 26, 12, 10, 180); p.rect(18, 28, 4, 6, 244)
    p.rect(30, 18, 10, 4, 200); p.rect(38, 20, 4, 4, 170)
    drop_y = 24 + frame * 4
    p.rect(40, drop_y, 2, 4, 255); p.rect(38, drop_y + 4, 6, 4, 216)
    p.rect(36, 44, 16, 2, 90)


def serve(p, frame):
    p.rect(4, 32, 56, 4, 224); p.rect(8, 36, 48, 4, 136)
    p.rect(16, 40, 32, 2, 92)
    p.rect(14, 26, 36, 6, 132); p.rect(20, 20, 26, 8, 170)
    p.rect(22, 18, 8, 4, 232); p.rect(34, 22, 6, 6, 246)
    # A glint is illustration motion; the completion check is authoritative text.
    x = [10, 24, 46, 24][frame]
    p.rect(x, 10, 2, 6, 160); p.rect(x - 2, 12, 6, 2, 160)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    icons = {}
    for key, label, draw in [('cut', '备菜', cut), ('fry', '下锅', fry), ('season', '调味', season), ('serve', '装盘', serve)]:
        pixels = Pixels()
        for frame in range(FRAMES):
            pixels.frame = frame
            draw(pixels, frame)
        (OUT / (key + '.png')).write_bytes(pixels.png())
        icons[key] = dict(file=key + '.png', label=label)
    manifest = dict(width=FRAME_WIDTH * FRAMES, height=FRAME_HEIGHT, frameWidth=FRAME_WIDTH,
                    frameHeight=FRAME_HEIGHT, columns=FRAMES, rows=1, fps=8,
                    color='green-only-rgba', pixelUnit=1, icons=icons,
                    provenance='Original procedural pixel artwork from cooking/art/build_dock.py')
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Built {len(icons)} original dock atlases at {OUT}')


if __name__ == '__main__':
    main()
