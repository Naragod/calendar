"""Day cells that draw a picture, lightened or darkened where the day's text asks for it."""
import math
from dataclasses import replace

from . import colors, picture
from .layout import Rect
from .model import HIGHLIGHT_RULES, MARK_CONTRAST, Patch, contrast_bars, dark_corner, make_cell, reads

CONTRAST_STEPS = (6.0, 4.5, MARK_CONTRAST)


def plain_cell(day, rect, box, marks, settings, font):
    """A day cell in one colour."""
    def cell(shade):
        return make_cell(day, rect, shade, marks, settings, font)

    def fill(contrast):
        return picture.readable(box[0], lambda shade: reads(cell(shade), marks, settings, font, contrast))
    return cell(first_contrast(day, fill, settings))


def tiled_cell(day, rect, box, marks, settings, font):
    """A day cell in small tiles. A dark corner darkens the tiles, and every tile keeps the contrast of
    every text in the box."""
    flat = replace(settings, highlight=replace(settings.highlight, days='none'))
    cell = make_cell(day, rect, colors.to_hex(average(box)), marks, flat, font)
    tiles = shade_corner(day, box, settings.highlight)

    def fills(contrast):
        bars = {(colors.parse(text.color), bar) for text, bar in contrast_bars(cell, marks, flat, font, contrast)}

        def passes(shade):
            return all(colors.contrast(ink, colors.parse(shade)) >= bar for ink, bar in bars)
        shades = [picture.readable(tile, passes) for tile in tiles]
        return None if None in shades else shades
    shades = first_contrast(day, fills, settings)
    return replace(cell, fill=colors.to_hex(average([colors.parse(shade) for shade in shades])),
                   tiles=tile_patches(rect, shades))


def tile_patches(rect, shades):
    """The shades as equal squares over `rect`, in reading order."""
    n = math.isqrt(len(shades))
    w, h = rect.w / n, rect.h / n
    return tuple(Patch(Rect(rect.x + i % n * w, rect.y + i // n * h, w, h), shade) for i, shade in enumerate(shades))


def shade_corner(day, box, cfg):
    """The box's tiles, darkening towards the bottom right on highlighted days."""
    if not HIGHLIGHT_RULES[cfg.days](day):
        return box
    n = math.isqrt(len(box))
    return [colors.mix(tile, colors.parse(dark_corner(colors.to_hex(tile), day.month, cfg)),
                       math.hypot(i % n + 0.5, i // n + 0.5) / math.hypot(n, n), 'srgb') for i, tile in enumerate(box)]


def average(rgbs):
    return tuple(sum(channel) / len(rgbs) for channel in zip(*rgbs))


def first_contrast(day, fill, settings):
    """`fill` at picture.mark_contrast. Names that miss it on every shade, as red does above 6.7, settle
    for the next step down."""
    wanted = settings.picture.mark_contrast
    for contrast in (wanted, *(step for step in CONTRAST_STEPS if step < wanted)):
        found = fill(contrast)
        if found:
            return found
    raise ValueError(f'no shade of the picture keeps the text readable on {day.date}. Try other colours for '
                     'labels, holidays or my_dates, a smaller highlight.darkness, or highlight.dark_colors = []')
