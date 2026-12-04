"""A picture drawn with the day boxes: read it, lay it over the grid, and give each box its tile colours."""
import io
import math
from pathlib import Path

import cairosvg
from PIL import Image, ImageFilter, ImageOps

from . import colors
from .logo import read as read_svg

ROOT = Path(__file__).resolve().parents[2]
FITS = ('cover', 'contain', 'stretch')      # config.validate accepts exactly these
MAX_TILES = 16              # tiles along a box side. More slows the render down
SHORT_SIDE, LONG_SIDE = 1000, 4000          # px: small pictures grow towards these, so cuts stay accurate
SUB, MIN_SUB = 12, 2        # sub-pixels per box side, and the fewest per tile side, to find the lines and edges
STANDOUT = 1 / 3            # share of a tile's sub-pixels that count as standing out
NEIGHBOURS = 1.5            # blur radius, in tiles, of the surroundings they stand out from
CLIP_DARK, CLIP_LIGHT = 0.15, 0.02          # share of the tiles a squeeze lets meet each end
STEPS = 100                 # shades tried between a colour and white or black


def day_colors(cfg, grid, slots):
    """The tile colours of each (row, col) box in `slots`: cfg.tiles rows of cfg.tiles, in reading order.
    The picture covers the whole grid, staircase and white tiles too."""
    image = on_background(cut(read(cfg.file), cfg.crop), cfg.background)
    image = pad(image, grid.width / grid.height, cfg.background) if cfg.fit == 'contain' else image
    box = cover_box(image.size, grid.width / grid.height) if cfg.fit == 'cover' else (0, 0, *image.size)
    n = cfg.tiles
    pixels = sample(image, box, grid.columns * n, grid.rows * n, cfg.detail, max(MIN_SUB, SUB // n))
    toned = tone([pixels[row * n + y][col * n + x] for row, col in slots for y in range(n) for x in range(n)],
                 cfg.saturation, cfg.lightness)
    return [toned[i:i + n * n] for i in range(0, len(toned), n * n)]


def read(file):
    """The picture as an RGBA image, right way up. `file` is relative to the project folder, or absolute."""
    data = draw_svg(file) if file.lower().endswith('.svg') else read_bytes(file)
    try:
        image = Image.open(io.BytesIO(data))
        return grow(to_rgba(ImageOps.exif_transpose(image)))
    except Exception as e:                  # Pillow raises many kinds
        raise ValueError(f'{file!r} is not a picture that opens here. Use PNG, JPG, WebP or SVG ({e})') from None


def read_bytes(file):
    try:
        return (ROOT / Path(file).expanduser()).read_bytes()
    except (OSError, RuntimeError):         # RuntimeError: a ~name with no home folder
        raise ValueError(f'found no file at {file!r}') from None


def draw_svg(file):
    _, (_, _, w, h) = read_svg(file)
    scale = min(SHORT_SIDE / min(w, h), LONG_SIDE / max(w, h))
    try:
        return cairosvg.svg2png(url=str(ROOT / Path(file).expanduser()), output_width=max(1, round(w * scale)),
                                output_height=max(1, round(h * scale)))
    except Exception as e:                  # cairosvg raises many kinds
        raise ValueError(f'{file!r} is an SVG file that does not draw ({e})') from None


def to_rgba(image):
    if image.mode.startswith('I'):          # 16-bit grey: Pillow would clip it to white
        image = image.convert('I').point(lambda v: v * (1 / 257) + 0.5).convert('L')
    return image.convert('RGBA')


def grow(image):
    """Small pictures grow by a whole number, each pixel a square, so a drawing with one pixel per box stays exact."""
    times = min(math.ceil(SHORT_SIDE / min(image.size)), max(1, LONG_SIDE // max(image.size)))
    return image.resize((image.width * times, image.height * times), Image.NEAREST) if times > 1 else image


def cut(image, crop):
    """The part of the picture inside `crop`: left, top, right, bottom, as shares of the picture."""
    left, top = (min(round(share * side), side - 1) for share, side in zip(crop[:2], image.size))
    right, bottom = (round(share * side) for share, side in zip(crop[2:], image.size))
    return image.crop((left, top, max(right, left + 1), max(bottom, top + 1)))


def on_background(image, background):
    base = Image.new('RGBA', image.size, _rgb255(background))
    return Image.alpha_composite(base, image).convert('RGB')


def cover_box(size, aspect):
    """The middle part of the picture with the grid's shape: left, top, right, bottom in pixels."""
    w, h = size
    new_w, new_h = min(w, h * aspect), min(h, w / aspect)
    return (w - new_w) / 2, (h - new_h) / 2, (w + new_w) / 2, (h + new_h) / 2


def pad(image, aspect, background):
    """The whole picture in the grid's shape, with edges in the background colour."""
    w, h = image.size
    new_w, new_h = max(w, round(h * aspect)), max(h, round(w / aspect))
    canvas = Image.new('RGB', (new_w, new_h), _rgb255(background))
    canvas.paste(image, ((new_w - w) // 2, (new_h - h) // 2))
    return canvas


def sample(image, box, columns, rows, detail, sub=SUB):
    """One colour per tile, as rows of (r, g, b). `detail` moves each tile from its average towards
    the part of it least like its surroundings, so thin lines and edges survive."""
    average = image.resize((columns, rows), Image.BOX, box=box)
    plain = [[_unit(average.getpixel((c, r))) for c in range(columns)] for r in range(rows)]
    if not detail:
        return plain
    fine = image.resize((columns * sub, rows * sub), Image.BOX, box=box)
    around = average.filter(ImageFilter.GaussianBlur(NEIGHBOURS))
    return [[colors.mix(plain[r][c], _standout(fine, sub, c, r, around.getpixel((c, r))), detail, 'oklab')
             for c in range(columns)] for r in range(rows)]


def _unit(rgb):
    return tuple(v / 255 for v in rgb)


def _rgb255(hex_color):
    return tuple(round(v * 255) for v in colors.parse(hex_color))


def _standout(fine, sub, col, row, around):
    """Mean of the tile's sub-pixels that differ most from `around`."""
    pixels = [fine.getpixel((col * sub + x, row * sub + y)) for x in range(sub) for y in range(sub)]
    pixels = sorted(pixels, key=lambda p: -math.dist(p, around))[:round(sub * sub * STANDOUT)]
    return _unit(sum(channel) / len(pixels) for channel in zip(*pixels))


def tone(rgbs, saturation, lightness):
    """Scale the colour strength, and squeeze or shift the tones into `lightness`. Tones never stretch, so a
    plain picture stays plain, and tones already inside stay as they are. A squeeze lets the darkest and
    lightest few tiles meet the ends, so one black corner does not flatten the rest."""
    labs = [colors.to_oklab(rgb) for rgb in rgbs]
    dark, light = lightness
    tones = sorted(lab[0] for lab in labs)
    if tones[0] < dark or tones[-1] > light:
        tones = tones[int(len(tones) * CLIP_DARK):len(tones) - int(len(tones) * CLIP_LIGHT)]
    lo, hi = tones[0], tones[-1]
    squeeze = min(1.0, (light - dark) / (hi - lo)) if hi > lo else 1.0
    start = max(dark, min(lo, light - squeeze * (hi - lo)))
    return [in_gamut((min(max(start + (L - lo) * squeeze, dark), light), a * saturation, b * saturation))
            for L, a, b in labs]


def in_gamut(lab):
    """The colour at this lightness and hue, with its strength cut to what sRGB can show."""
    def shown(share):
        rgb = colors.from_oklab((lab[0], lab[1] * share, lab[2] * share))
        return rgb, math.dist(colors.to_oklab(rgb), (lab[0], lab[1] * share, lab[2] * share)) < 0.002
    rgb, fits = shown(1.0)
    if fits:
        return rgb
    low, high = 0.0, 1.0
    for _ in range(12):
        middle = (low + high) / 2
        low, high = (middle, high) if shown(middle)[1] else (low, middle)
    return shown(low)[0]


def readable(rgb, passes):
    """`rgb` as hex, or the nearest shade of it, towards white or black, that `passes`. None when none does."""
    for i in range(STEPS + 1):
        for end in ((1, 1, 1), (0, 0, 0)):
            shade = colors.to_hex(colors.mix(rgb, end, i / STEPS, 'oklab'))
            if passes(shade):
                return shade
    return None
