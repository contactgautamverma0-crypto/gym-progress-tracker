"""Checks a profile picture, banner or shared photo before it's kept.

The browser cuts the photo to a small JPEG before sending it (static/js/profile.js), square for a picture
and twice as wide as it's tall for a banner. That also leaves out where it was taken. Anyone could send
something else, so the server looks for itself: a real, small JPEG or nothing.
"""

from __future__ import annotations

from typing import Optional, Tuple

MOST_BYTES = 56 * 1024
LARGEST = 640  # pixels a side
BANNER_MOST_BYTES = 120 * 1024
BANNER_WIDEST = 1280  # pixels
POST_MOST_BYTES = 240 * 1024
POST_WIDEST = 1080
POST_TALLEST = 1920
_SIZES = {0xC0, 0xC1, 0xC2}  # the JPEG parts that say how big it is, for the kinds browsers can make


def jpeg_size(data: bytes) -> Optional[Tuple[int, int]]:
    """The width and height of a JPEG, or None if it isn't one."""
    if not data.startswith(b"\xff\xd8\xff"):
        return None
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        kind, length = data[at + 1], int.from_bytes(data[at + 2 : at + 4], "big")
        if kind in _SIZES:
            return int.from_bytes(data[at + 7 : at + 9], "big"), int.from_bytes(data[at + 5 : at + 7], "big")
        if length < 2 or kind == 0xDA:
            return None
        at += 2 + length
    return None


def acceptable(data: bytes) -> bool:
    size = jpeg_size(data) if len(data) <= MOST_BYTES else None
    return size is not None and size[0] == size[1] and 32 <= size[0] <= LARGEST


def acceptable_post(data: bytes) -> Optional[Tuple[int, int]]:
    """How big a story or post's picture is, or None if it can't be used."""
    size = jpeg_size(data) if len(data) <= POST_MOST_BYTES else None
    if size is None or not (200 <= size[0] <= POST_WIDEST and 200 <= size[1] <= POST_TALLEST):
        return None
    return size if 0.5 <= size[0] / size[1] <= 1.3 else None


def acceptable_banner(data: bytes) -> bool:
    size = jpeg_size(data) if len(data) <= BANNER_MOST_BYTES else None
    return size is not None and size[0] == 2 * size[1] and 64 <= size[0] <= BANNER_WIDEST
