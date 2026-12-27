"""Draws the app's icons from the logo in static/brand.svg.

    pip install playwright && playwright install chromium
    python tools/build_icons.py

The logo is lime on a dark background, and has to stay that way round. iPhones set to dark icons
swap an icon's bright background for black, so a dark logo on lime would disappear.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

STATIC = Path(__file__).resolve().parent.parent / "gym_tracker" / "static"
BACKGROUND = "#0b0f14"
MARK = re.search(r'<symbol id="mark" viewBox="0 0 48 48">(.*?)</symbol>', (STATIC / "brand.svg").read_text(), re.S)
MIDDLE = (24, 24.2)  # the bubble with its tail, a little below the middle of the 48 x 48 drawing


def icon(share: float, corner: float = 0) -> str:
    """A 64 x 64 icon with the bubble `share` of it wide, as SVG."""
    scale = 64 * share / 40
    x, y = 32 - MIDDLE[0] * scale, 32 - MIDDLE[1] * scale
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">'
        f'<rect width="64" height="64" rx="{corner}" fill="{BACKGROUND}"/>'
        f'<g transform="translate({x:.2f} {y:.2f}) scale({scale:.4f})">{MARK.group(1)}</g></svg>\n'
    )


def main() -> None:
    (STATIC / "favicon.svg").write_text(icon(0.78, corner=14))
    pictures = {
        # iPhones round the corners themselves, and want no see-through pixels.
        "apple-touch-icon.png": (180, icon(0.7), False),
        "icon-192.png": (192, icon(0.7, corner=14), True),
        "icon-512.png": (512, icon(0.7, corner=14), True),
        # Android may cut this one to a circle, so the logo stays well inside.
        "icon-maskable-512.png": (512, icon(0.56), False),
    }
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for name, (size, svg, see_through) in pictures.items():
            page.set_viewport_size({"width": size, "height": size})
            page.set_content(f"<style>body{{margin:0}}svg{{display:block;width:{size}px;height:{size}px}}</style>{svg}")
            image = Image.open(io.BytesIO(page.screenshot(omit_background=True)))
            if see_through:
                image.save(STATIC / "icons" / name, optimize=True)
            else:
                image.convert("RGB").save(STATIC / "icons" / name, optimize=True)
            print(name, image.size)
        browser.close()


if __name__ == "__main__":
    main()
