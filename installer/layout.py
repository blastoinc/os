"""Select initial installer geometry using the monitor work area in logical pixels."""
from typing import NamedTuple


class Layout(NamedTuple):
    width: int
    height: int
    side: int
    margin: int
    spacing: int


def layout(width, height):
    if width < 1 or height < 1:
        raise ValueError("Expected a positive display size")
    # Work areas exclude panels. Leave additional room for window decorations.
    w, h = min(780, max(1, width - 40)), min(620, max(1, height - 64))
    # Leave at least 500 logical pixels for the form beside the artwork.
    if w >= 500 + 218 + 2 * 28 and h >= 584:
        return Layout(w, h, 218, 28, 13)
    if w >= 704 and h >= 428:
        return Layout(w, h, 152, 18, 8)
    return Layout(w, h, 0, 16, 8)
