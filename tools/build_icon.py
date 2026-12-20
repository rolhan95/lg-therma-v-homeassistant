"""Draw the brand icon of the integration (a neutral heat pump fan symbol).

Version 1.0.0 (2026-12-20): first version.

Needs Pillow. Run: python tools/build_icon.py
Writes brand/icon.png (256 px) and brand/icon@2x.png (512 px).
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

TARGET = Path(__file__).parent.parent / "custom_components" / "lg_therma_v" / "brand"

NAVY = (10, 26, 46, 255)
TURQUOISE = (20, 200, 192, 255)
BLUE = (14, 143, 196, 255)
WHITE = (244, 248, 251, 255)

SCALE = 4  # supersampling
SIZE = 512


def draw() -> Image.Image:
    """Return the icon at 512 px."""
    s = SIZE * SCALE
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=NAVY)

    cx = cy = s / 2
    outer = s * 0.36
    ring = s * 0.045
    d.ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=TURQUOISE)
    inner = outer - ring
    d.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), fill=NAVY)

    # three fan blades
    blade_length = inner * 0.86
    for index in range(3):
        angle = math.radians(index * 120 - 90)
        points = []
        for step in range(41):
            t = step / 40
            # leading edge: curved outwards
            r = blade_length * t
            a = angle + 0.95 * t**1.4
            points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        for step in range(40, -1, -1):
            t = step / 40
            r = blade_length * t
            a = angle + 0.95 * t**1.4 - 0.75 * math.sin(math.pi * t**0.8)
            points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        d.polygon(points, fill=BLUE if index else WHITE)

    hub = s * 0.055
    d.ellipse((cx - hub, cy - hub, cx + hub, cy + hub), fill=TURQUOISE)
    return image.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> None:
    """Write both sizes."""
    TARGET.mkdir(parents=True, exist_ok=True)
    icon = draw()
    icon.save(TARGET / "icon@2x.png")
    icon.resize((256, 256), Image.LANCZOS).save(TARGET / "icon.png")
    print(f"written {TARGET}")


if __name__ == "__main__":
    main()
