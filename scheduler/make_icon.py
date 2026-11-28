"""Draw the the app icon (hexagon + S) without image libraries; writes PNGs for the web app
and a multi-size .ico for Windows shortcuts. Run: python scheduler/make_icon.py"""
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BG = (7, 10, 16)
FILL = (15, 20, 32)
CYAN = (34, 211, 238)


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def render(size: int) -> bytes:
    s = size / 256
    c = 128 * s
    hexr = 112 * s
    hexpts = [(c + hexr * math.cos(math.radians(a)), c + hexr * math.sin(math.radians(a)))
              for a in (-90, -30, 30, 90, 150, 210)]
    hexsegs = list(zip(hexpts, hexpts[1:] + hexpts[:1]))
    # A rising three-bar chart: neutral "analytics" mark (each user names the app themselves).
    bars = [((90, 172), (90, 128)), ((128, 172), (128, 104)), ((166, 172), (166, 80))]
    glyph_segs = [((x1 * s, y1 * s), (x2 * s, y2 * s)) for (x1, y1), (x2, y2) in bars]
    stroke_hex, stroke_w = max(1.2, 9 * s), max(1.6, 22 * s)

    def inside(px, py):
        for (ax, ay), (bx, by) in hexsegs:
            if (bx - ax) * (py - ay) - (by - ay) * (px - ax) < 0:
                return False
        return True

    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            px, py = x + 0.5, y + 0.5
            dh = min(_seg_dist(px, py, *a, *b) for a, b in hexsegs)
            dw = min(_seg_dist(px, py, *a, *b) for a, b in glyph_segs)
            a_hex = max(0.0, min(1.0, stroke_hex / 2 - dh + 0.5))
            a_w = max(0.0, min(1.0, stroke_w / 2 - dw + 0.5))
            glow = max(0.0, 1 - dh / (18 * s)) * 0.35
            base = FILL if inside(px, py) else BG
            col = [base[i] + (CYAN[i] - base[i]) * glow for i in range(3)]
            a = max(a_hex, a_w)
            col = [int(col[i] + (CYAN[i] - col[i]) * a) for i in range(3)]
            alpha = 255 if inside(px, py) or a > 0 or glow > 0.02 else 0
            row += bytes(col + [alpha])
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico(pngs: dict[int, bytes]) -> bytes:
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, blobs = b"", b""
    for size, data in pngs.items():
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    return head + entries + blobs


if __name__ == "__main__":
    pub = ROOT / "frontend" / "public"
    pub.mkdir(exist_ok=True)
    for n in (192, 512):
        (pub / f"icon-{n}.png").write_bytes(render(n))
    (ROOT / "scheduler" / "hq.ico").write_bytes(ico({n: render(n) for n in (16, 32, 48, 256)}))
    print("icons written")
