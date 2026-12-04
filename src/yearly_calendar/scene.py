"""Assemble a year's scene: grid, day cells, legend tiles, month borders, frame, title and logo."""
from dataclasses import replace

from . import colors, picture
from .dates import year_days
from .layout import build_grid, grid_lines, offset_outline, outline
from .legend import TILE_CELLS, legend_tiles, make_legend
from .logo import by_title
from .model import MARK_CONTRAST, Scene, day_colors, day_marks, fit_grid, make_cell, make_title, month_dividers, \
    page_size, reads

CONTRAST_STEPS = (6.0, 4.5, MARK_CONTRAST)


def build_scene(year, settings, font):
    days = year_days(year, settings.labels.week_numbering)
    g = settings.grid
    tiles = legend_tiles(settings)
    grid = build_grid(len(days), g.columns, g.cell_width, g.cell_height, g.staircase, (TILE_CELLS,) * len(tiles))
    grid, scale = fit_grid(grid, settings.page, settings.lines.frame) if settings.page.fit else (grid, 1.0)
    width, height = page_size(grid, settings.page, settings.lines.frame, scale)
    grid = replace(grid, x=(width - grid.width) / 2, y=(height - grid.height) / 2)
    slots = grid.slots()[grid.spare:]
    marks = day_marks(year, settings)
    fills = picture_fills(days, grid, slots, marks, settings, font) if settings.picture.file else \
        [colors.to_hex(c) for c in day_colors(days, settings.colors)]
    cells = tuple(make_cell(day, grid.cell_rect(*slot), fill, marks.get(day.date, []), settings, font)
                  for day, slot, fill in zip(days, slots, fills))
    holiday_labels = [settings.holidays.label] if settings.holidays.country else []
    legend, samples, outlines = make_legend(tiles, grid, days, fills[0], holiday_labels, settings, font)
    lines, inner = settings.lines, outline(grid)
    return Scene(
        width=width, height=height, background=settings.page.background, cells=cells, legend=legend + samples,
        line_color=lines.color, cell_border=lines.cell_border, grid_lines=tuple(grid_lines(grid)),
        month_divider=lines.month_divider,
        dividers=tuple(month_dividers(days, slots, grid, lines.month_divider_style == 'fade')),
        frame_outer=tuple(offset_outline(inner, lines.frame)), frame_inner=tuple(inner),
        patches=outlines, title=make_title(year, grid, settings.title, font),
        logo=by_title(year, grid, settings, font), scale=scale)


def picture_fills(days, grid, slots, marks, settings, font):
    """The picture's colour for each day, lightened or darkened where the day's text asks for it."""
    rgbs = picture.day_colors(settings.picture, grid, slots)
    return [readable_fill(day, grid.cell_rect(*slot), rgb, marks.get(day.date, []), settings, font)
            for day, slot, rgb in zip(days, slots, rgbs)]


def readable_fill(day, rect, rgb, marks, settings, font):
    """The nearest shade of `rgb` on which the day's text reads. Names that miss mark_contrast on every
    shade, as red does above 6.7, settle for the next step down."""
    wanted = settings.picture.mark_contrast
    for contrast in (wanted, *(step for step in CONTRAST_STEPS if step < wanted)):
        def passes(shade):
            return reads(make_cell(day, rect, shade, marks, settings, font), marks, settings, font, contrast)
        fill = picture.readable(rgb, passes)
        if fill:
            return fill
    raise ValueError(f'no shade of the picture keeps the text readable on {day.date}. Try a darker labels.color, '
                     'holidays.color or my_dates.color, a smaller highlight.darkness, or highlight.dark_colors = []')
