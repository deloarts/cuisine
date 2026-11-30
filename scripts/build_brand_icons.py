#!/usr/bin/env python3
"""
Draws Cuisine's mark, a Kipferl that doubles as the letter C, and writes every
icon the app ships from it: the favicon, the installed app's icons and the bare
mark the interface shows next to the instance name.

Usage:
    python3 scripts/build_brand_icons.py

The icons change rarely, so this is a manual tool, not part of the build. Run
it after changing the geometry or the colours below and commit its output.
The PNGs are rendered with rsvg-convert when it is on the PATH (librsvg2-bin on
Debian and Ubuntu, librsvg on Homebrew), otherwise with the CairoSVG package.
Pillow writes favicon.ico.

Two installed-app icons fill their whole square on purpose. iOS paints the
transparent parts of apple-touch-icon.png black before it rounds the corners
itself, and Android crops a maskable icon to its launcher's shape, keeping only
the centre circle of 80 percent, so the mark there is smaller.
"""

import io
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC = REPO_ROOT / "frontend" / "public"
ICONS = PUBLIC / "icons"
UI_MARK = REPO_ROOT / "frontend" / "src" / "assets" / "brand" / "kipferl.svg"

CRUST = "#D9A066"
SEAM = "#F6E3C1"
SHINE = "#EFC48E"
CREAM = "#F4EBDD"

# The Kipferl is drawn as arcs of one circle, each a stroke of the crust colour
# over a slightly wider stroke of the seam colour. The pieces are listed in
# drawing order, the thin ends first and the thick centre last, so every piece
# overlaps the one before it. Each entry is (path, crust width).
SEGMENTS = (
    ("M208.6 55.5 A32 32 0 0 0 198.9 49.9", 14),
    ("M193.6 111.5 A32 32 0 0 0 206.4 106.2", 15),
    ("M198.9 49.9 A32 32 0 0 0 182.4 48.5", 20),
    ("M177.1 110.1 A32 32 0 0 0 193.6 111.5", 20),
    ("M182.4 48.5 A32 32 0 0 0 165.4 57.4", 27),
    ("M161.8 98.4 A32 32 0 0 0 177.1 110.1", 27),
    ("M165.4 57.4 A32 32 0 0 0 161.8 98.4", 34),
)
SHINE_PATH = "M153.4 60 A40 40 0 0 0 150.4 93.7"

# The mark's bounding box in its own coordinates, strokes included.
X0, Y0, X1, Y1 = 137.5, 33.5, 217.25, 125.25
WIDTH, HEIGHT = X1 - X0, Y1 - Y0
CENTRE_X, CENTRE_Y = (X0 + X1) / 2, (Y0 + Y1) / 2


def kipferl(seam_extra: float = 3, shine: bool = True) -> str:
    """The mark's SVG group. Small sizes take wider seams and no shine, which
    would otherwise blur into the crust."""
    parts = ['<g fill="none" stroke-linecap="round">']
    for path, width in SEGMENTS:
        parts.append(f'<path d="{path}" stroke="{SEAM}" stroke-width="{width + seam_extra}"/>')
        parts.append(f'<path d="{path}" stroke="{CRUST}" stroke-width="{width}"/>')
    if shine:
        parts.append(f'<path d="{SHINE_PATH}" stroke="{SHINE}" stroke-width="5" opacity="0.8"/>')
    parts.append("</g>")
    return "".join(parts)


def placed(cx: float, cy: float, height: float, seam_extra: float = 3, shine: bool = True) -> str:
    """The mark scaled to the given height and centred on (cx, cy)."""
    scale = height / HEIGHT
    dx, dy = cx - CENTRE_X * scale, cy - CENTRE_Y * scale
    return (
        f'<g transform="translate({dx:.3f},{dy:.3f}) scale({scale:.4f})">'
        + kipferl(seam_extra, shine)
        + "</g>"
    )


def document(size: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img"><title>Cuisine</title>{body}</svg>\n'
    )


def tile(
    size: int, mark_ratio: float, radius: float = 0, seam_extra: float = 3, shine: bool = True
) -> str:
    """A cream square with the mark centred on it. Without a radius the square
    fills the image, for the icons the platform crops itself."""
    corner = f' rx="{radius}"' if radius else ""
    background = f'<rect width="{size}" height="{size}"{corner} fill="{CREAM}"/>'
    half = size / 2
    return document(size, background + placed(half, half, size * mark_ratio, seam_extra, shine))


def bare_mark() -> str:
    pad = 4
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{X0 - pad} {Y0 - pad} {WIDTH + 2 * pad} {HEIGHT + 2 * pad}" '
        f'role="img"><title>Cuisine</title>{kipferl()}</svg>\n'
    )


def render(svg: str, size: int) -> bytes:
    """The SVG as a PNG of size by size pixels."""
    if shutil.which("rsvg-convert"):
        result = subprocess.run(
            ["rsvg-convert", "-w", str(size), "-h", str(size)],
            input=svg.encode(),
            capture_output=True,
            check=True,
        )
        return result.stdout
    try:
        import cairosvg  # type: ignore[import-not-found]
    except ImportError:
        sys.exit("Needs rsvg-convert on the PATH or the cairosvg package.")
    png: bytes = cairosvg.svg2png(bytestring=svg.encode(), output_width=size, output_height=size)
    return png


def main() -> int:
    ICONS.mkdir(parents=True, exist_ok=True)
    UI_MARK.parent.mkdir(parents=True, exist_ok=True)

    # The rounded tile for browsers and desktops, which show an icon as it is.
    app_tile = tile(512, 380 / 512, radius=112)
    # The favicon has no tile, so the mark fills nearly the whole square, and
    # its wider seams outline it on a light tab bar as well as on a dark one.
    # The shine is left out, since at this size it would blur into the crust.
    favicon = document(32, placed(16, 16, 29, seam_extra=7, shine=False))
    # Full-bleed squares for the platforms that apply their own mask.
    maskable = tile(512, 340 / 512)
    apple = tile(180, 122 / 180)

    outputs: dict[Path, bytes] = {
        UI_MARK: bare_mark().encode(),
        PUBLIC / "favicon.svg": favicon.encode(),
        ICONS / "icon-192.png": render(app_tile, 192),
        ICONS / "icon-512.png": render(app_tile, 512),
        ICONS / "icon-maskable-512.png": render(maskable, 512),
        ICONS / "apple-touch-icon.png": render(apple, 180),
    }

    ico = io.BytesIO()
    Image.open(io.BytesIO(render(favicon, 48))).save(
        ico, format="ICO", sizes=[(16, 16), (32, 32), (48, 48)]
    )
    outputs[PUBLIC / "favicon.ico"] = ico.getvalue()

    for path, content in outputs.items():
        path.write_bytes(content)
        print(path.relative_to(REPO_ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
