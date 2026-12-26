"""Draw the PNG app icons (same design as icons/icon.svg) with no extra libraries."""
import math
import struct
import zlib
from pathlib import Path

ICONS = Path(__file__).resolve().parent.parent / "icons"
GREEN, WHITE, RED = (11, 77, 51), (255, 255, 255), (192, 22, 28)


def in_round_rect(x, y, x0, y0, w, h, r):
    if not (x0 <= x < x0 + w and y0 <= y < y0 + h):
        return False
    cx = min(max(x, x0 + r), x0 + w - r)
    cy = min(max(y, y0 + r), y0 + h - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def pixel(x, y, full_bleed):
    """Colour at a point in the 512x512 design space."""
    if not full_bleed and not in_round_rect(x, y, 0, 0, 512, 512, 96):
        return None
    c = GREEN
    if in_round_rect(x, y, 96, 120, 320, 292, 28):
        c = RED if y < 196 else WHITE
    if in_round_rect(x, y, 160, 88, 32, 72, 14) or in_round_rect(x, y, 320, 88, 32, 72, 14):
        c = WHITE
    if abs(math.hypot(x - 256, y - 304) - 72) <= 11:
        c = GREEN
    if seg_dist(x, y, 256, 262, 256, 306) <= 10 or seg_dist(x, y, 256, 306, 286, 326) <= 10:
        c = GREEN
    return c


def write_png(path, size, full_bleed=False):
    s = 512 / size
    rows = []
    for j in range(size):
        row = bytearray([0])
        for i in range(size):
            # 2x2 supersampling for smoother edges
            acc, n = [0, 0, 0, 0], 0
            for dx in (0.25, 0.75):
                for dy in (0.25, 0.75):
                    c = pixel((i + dx) * s, (j + dy) * s, full_bleed)
                    n += 1
                    if c:
                        acc[0] += c[0]; acc[1] += c[1]; acc[2] += c[2]; acc[3] += 255
            row += bytes(int(v / n) for v in acc)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    path.write_bytes(png)


if __name__ == "__main__":
    ICONS.mkdir(exist_ok=True)
    write_png(ICONS / "icon-192.png", 192, full_bleed=True)
    write_png(ICONS / "icon-512.png", 512, full_bleed=True)
    write_png(ICONS / "apple-touch-icon.png", 180, full_bleed=True)
    print("icons written")
