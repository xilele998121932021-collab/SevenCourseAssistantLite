"""Build the Windows application icon from the supplied doodle image."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

OUTPUT = Path(__file__).with_name("icon.ico")
PREVIEW = Path(__file__).with_name("icon_preview.png")

CANVAS = 1024
MARGIN = 28
CORNER = 210
DOODLE_BOX = 700  # target height/width budget for the artwork


def rounded_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size - 1, size - 1), radius=radius, fill=255
    )
    return mask


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Doodle image on a white background")
    art = Image.open(parser.parse_args().source).convert("RGB")
    # Trim the white page down to the ink, with a little breathing room.
    gray = art.convert("L")
    bbox = gray.point(lambda value: 255 if value < 245 else 0).getbbox()
    art = art.crop(bbox)

    # Keep the original stroke proportions while fitting the tile.
    scale = min(DOODLE_BOX / art.width, DOODLE_BOX / art.height)
    art = art.resize(
        (max(1, round(art.width * scale)), max(1, round(art.height * scale))),
        Image.LANCZOS,
    )

    tile = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    background = Image.new("RGBA", (CANVAS - 2 * MARGIN, CANVAS - 2 * MARGIN), (255, 255, 255, 255))
    tile.paste(background, (MARGIN, MARGIN))
    tile.putalpha(rounded_mask(CANVAS, CORNER))

    # A hairline edge keeps the white tile visible on light backgrounds.
    border = ImageDraw.Draw(tile)
    border.rounded_rectangle(
        (MARGIN, MARGIN, CANVAS - MARGIN - 1, CANVAS - MARGIN - 1),
        radius=CORNER - MARGIN // 2,
        outline=(222, 227, 232, 255),
        width=6,
    )

    x = (CANVAS - art.width) // 2
    y = (CANVAS - art.height) // 2
    tile.paste(art.convert("RGBA"), (x, y))

    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    tile.save(OUTPUT, format="ICO", sizes=[(s, s) for s in sizes])
    tile.resize((512, 512), Image.LANCZOS).save(PREVIEW)

    print(f"wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    print(f"wrote {PREVIEW}")


if __name__ == "__main__":
    main()
