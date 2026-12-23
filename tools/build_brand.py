"""Draw the brand images of the integration: icon and logo, light and dark.

The icon is a neutral heat pump fan symbol, the logo shows it with the name of
the integration next to it.

Version 1.1.0 (2026-12-23): also draws the logo (light and dark); the script
    was called build_icon.py before. The icon is unchanged.
Version 1.0.0 (2026-12-20): first version.

Needs Pillow and the font Poppins SemiBold as a file (TTF, OTF or WOFF).
Run: python tools/build_brand.py path/to/Poppins-SemiBold.ttf

Writes into custom_components/lg_therma_v/brand:
  icon.png, icon@2x.png                 256 px and 512 px
  logo.png, logo@2x.png                 256 px and 512 px high, dark text
  dark_logo.png, dark_logo@2x.png       the same with light text
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont

TARGET = Path(__file__).parent.parent / "custom_components" / "lg_therma_v" / "brand"

NAVY = (10, 26, 46, 255)
TURQUOISE = (20, 200, 192, 255)
BLUE = (14, 143, 196, 255)
WHITE = (244, 248, 251, 255)
SUDERLAND_BLUE = (20, 96, 200, 255)

NAME = "LG Therma V"
SUFFIX = "Modbus"

SCALE = 4  # supersampling
SIZE = 512


def draw_large() -> Image.Image:
    """Return the icon, supersampled."""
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
    return image


def draw_logo(
    icon: Image.Image,
    font_file: str,
    name: tuple[int, int, int, int],
    suffix: tuple[int, int, int, int],
) -> Image.Image:
    """Return the logo, supersampled: the icon with the name to its right."""
    size = icon.height
    font = ImageFont.truetype(font_file, int(size * 0.46))
    gap = int(size * 0.24)
    word_gap = int(size * 0.13)

    # The capitals decide the vertical position: their middle is the icon's.
    cap_top, cap_bottom = font.getbbox("LT")[1], font.getbbox("LT")[3]
    top = (size - (cap_bottom - cap_top)) // 2 - cap_top
    name_width = int(font.getlength(NAME))
    suffix_width = int(font.getlength(SUFFIX))

    width = size + gap + name_width + word_gap + suffix_width
    image = Image.new("RGBA", (width, size), (0, 0, 0, 0))
    image.paste(icon, (0, 0), icon)
    d = ImageDraw.Draw(image)
    left = size + gap
    d.text((left, top), NAME, font=font, fill=name)
    d.text((left + name_width + word_gap, top), SUFFIX, font=font, fill=suffix)
    box = image.getbbox()
    return image.crop((0, 0, box[2], size)) if box else image


def save_logo(image: Image.Image, name: str) -> None:
    """Write the logo 256 px and 512 px high."""
    for height, file_name in ((SIZE // 2, f"{name}.png"), (SIZE, f"{name}@2x.png")):
        width = round(image.width * height / image.height)
        image.resize((width, height), Image.LANCZOS).save(
            TARGET / file_name, optimize=True
        )


def main() -> int:
    """Write all brand images."""
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    font_file = sys.argv[1]
    TARGET.mkdir(parents=True, exist_ok=True)
    large = draw_large()
    icon = large.resize((SIZE, SIZE), Image.LANCZOS)
    icon.save(TARGET / "icon@2x.png")
    icon.resize((256, 256), Image.LANCZOS).save(TARGET / "icon.png")
    save_logo(draw_logo(large, font_file, NAVY, SUDERLAND_BLUE), "logo")
    save_logo(draw_logo(large, font_file, WHITE, TURQUOISE), "dark_logo")
    print(f"written {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
