"""Pictures drawn with the day boxes. Every test makes its own picture."""
import math
import random
import re
from io import BytesIO

import pytest
from PIL import Image

from yearly_calendar import cli, colors, config, picture
from yearly_calendar.export import render
from yearly_calendar.font import Font
from yearly_calendar.model import ink_backgrounds
from yearly_calendar.scene import build_scene
from yearly_calendar.svg import _tiles, to_svg

EXACT = ['picture.fit="stretch"', 'picture.detail=0', 'picture.saturation=1', 'picture.lightness=[0,1]',
         'picture.mark_contrast=3', 'holidays.country=""', 'highlight.days="none"']
PALE = [(255, 214, 224), (195, 240, 255), (255, 243, 176), (200, 255, 200)]     # black text reads on all of them


@pytest.fixture(scope='module')
def font():
    return Font.load()


@pytest.fixture
def save(tmp_path):
    def save(image, name='picture.png', **options):
        path = tmp_path / name
        image.save(path, **options)
        return str(path)
    return save


def load(file, *overrides, layers=()):
    return config.load(list(layers), [f'picture.file="{file}"', *overrides])


def spots(scene, columns):
    """{(row, col): fill} of the day boxes."""
    right = max(c.rect.x + c.rect.w for c in scene.cells)
    bottom = max(c.rect.y + c.rect.h for c in scene.cells)
    w, h = scene.cells[0].rect.w, scene.cells[0].rect.h
    rows = math.ceil((len(scene.cells)) / columns)
    return {(rows - round((bottom - c.rect.y) / h), columns - round((right - c.rect.x) / w)): c.fill
            for c in scene.cells}


def rgb(fill):
    return tuple(round(v * 255) for v in colors.parse(fill))


def noise(seed, size=(60, 40)):
    rng = random.Random(seed)
    image = Image.new('RGB', size)
    image.putdata([tuple(rng.randrange(256) for _ in range(3)) for _ in range(size[0] * size[1])])
    return image


def halves(size, left, right):
    image = Image.new('RGB', size, left)
    image.paste(right, (size[0] // 2, 0, *size))
    return image


# --- the right pixel on the right day ---------------------------------------------------

@pytest.mark.parametrize('size', [None, '36x48', '24x36'])
@pytest.mark.parametrize('year', [2026, 2027, 2028])
def test_each_box_takes_its_own_pixel(font, save, year, size):
    """21 x 18 px: one pixel per box, kept exact."""
    rng = random.Random(1)
    image = Image.new('RGB', (21, 18))
    image.putdata([rng.choice(PALE) for _ in range(21 * 18)])
    s = load(save(image), *EXACT, *(cli.overrides_from(cli.parse_args([str(year), '--size', size])) if size else []))
    found = spots(build_scene(year, s, font), 21)
    assert len(found) == (366 if year == 2028 else 365)
    for (row, col), fill in found.items():
        assert max(abs(a - b) for a, b in zip(rgb(fill), image.getpixel((col, row)))) <= 1, (row, col)


@pytest.mark.parametrize('columns', [20, 25, 30])
def test_other_grids(font, save, columns):
    rows = math.ceil(365 / columns)
    rng = random.Random(2)
    image = Image.new('RGB', (columns, rows))
    image.putdata([rng.choice(PALE) for _ in range(columns * rows)])
    s = load(save(image), *EXACT, f'grid.columns={columns}', 'page.width="auto"', 'page.height="auto"',
             'overview.show=false', 'legend.show=false', 'key.show=false', 'title.text=""')
    for (row, col), fill in spots(build_scene(2027, s, font), columns).items():
        assert max(abs(a - b) for a, b in zip(rgb(fill), image.getpixel((col, row)))) <= 1


def test_pixel_drawing_survives_detail(font, save):
    """Every sub-pixel in a box is the same, so detail changes nothing."""
    file = save(Image.effect_noise((21, 18), 40).convert('RGB').point(lambda v: 160 + v // 3))
    plain = [c.fill for c in build_scene(2027, load(file, *EXACT), font).cells]
    sharp = [c.fill for c in build_scene(2027, load(file, *EXACT, 'picture.detail=1'), font).cells]
    assert plain == sharp


# --- fit, crop, background --------------------------------------------------------------

@pytest.mark.parametrize('fit, size, edge', [
    ('cover', (4000, 100), 'picture'), ('cover', (100, 4000), 'picture'),
    ('contain', (2000, 200), 'background'), ('contain', (200, 2000), 'background'),
    ('stretch', (2000, 200), 'picture'), ('stretch', (200, 2000), 'picture')])
def test_fit_at_the_edges(font, save, fit, size, edge):
    s = load(save(Image.new('RGB', size, (255, 214, 224))), *EXACT, f'picture.fit="{fit}"',
             'picture.background="#c3f0ff"')
    found = spots(build_scene(2027, s, font), 21)
    corner = {'picture': '#ffd6e0', 'background': '#c3f0ff'}[edge]
    assert found[(17, 20)] == corner and found[(8, 10)] == '#ffd6e0'


def test_cover_keeps_the_middle(font, save):
    """A wide strip: yellow ends trimmed away, blue left half and pink right half of the middle stay."""
    image = Image.new('RGB', (4000, 100), (255, 243, 176))
    image.paste(halves((150, 100), (195, 240, 255), (255, 214, 224)), (1925, 0))
    found = spots(build_scene(2027, load(save(image), *EXACT, 'picture.fit="cover"'), font), 21)
    assert found[(10, 2)] == '#c3f0ff' and found[(10, 18)] == '#ffd6e0'
    assert '#fff3b0' not in {fill for (_, col), fill in found.items() if 2 <= col <= 18}


def test_cover_box_has_the_grid_shape_and_stays_inside():
    for size in [(100, 100), (1000, 10), (10, 1000), (7, 5)]:
        left, top, right, bottom = picture.cover_box(size, 1.5)
        assert 0 <= left < right <= size[0] and 0 <= top < bottom <= size[1]
        assert (right - left) / (bottom - top) == pytest.approx(1.5)


@pytest.mark.parametrize('crop, color', [([0, 0, 0.5, 0.5], 0), ([0.5, 0, 1, 0.5], 1),
                                         ([0, 0.5, 0.5, 1], 2), ([0.5, 0.5, 1, 1], 3)])
def test_crop_picks_its_part(font, save, crop, color):
    image = Image.new('RGB', (2, 2))
    image.putdata(PALE)
    cells = build_scene(2027, load(save(image), *EXACT, f'picture.crop={crop}'), font).cells
    assert {rgb(c.fill) for c in cells} == {PALE[color]}


@pytest.mark.parametrize('crop, color', [([0, 0, 0.0001, 0.0001], 0), ([0.9999, 0.9999, 1, 1], 3)])
def test_tiny_crop_keeps_at_least_one_pixel(font, save, crop, color):
    image = Image.new('RGB', (2, 2))
    image.putdata(PALE)
    cells = build_scene(2027, load(save(image), *EXACT, f'picture.crop={crop}'), font).cells
    assert {rgb(c.fill) for c in cells} == {PALE[color]}


def test_clear_parts_show_the_background(font, save):
    image = Image.new('RGBA', (21, 18), (0, 0, 0, 0))
    image.paste((255, 214, 224, 255), (0, 9, 21, 18))
    for detail in (0, 1):
        found = spots(build_scene(2027, load(save(image), *EXACT, 'picture.background="#c3f0ff"',
                                             f'picture.detail={detail}'), font), 21)
        assert found[(5, 10)] == '#c3f0ff' and found[(14, 10)] == '#ffd6e0'


# --- file kinds -------------------------------------------------------------------------

@pytest.mark.parametrize('mode, name', [('RGB', 'a.png'), ('RGBA', 'a.png'), ('P', 'a.png'), ('L', 'a.png'),
                                        ('LA', 'a.png'), ('1', 'a.png'), ('RGB', 'a.jpg'), ('CMYK', 'a.jpg'),
                                        ('L', 'a.jpg'), ('RGB', 'a.webp'), ('RGBA', 'a.webp'), ('RGB', 'a.PNG')])
def test_file_kinds(save, mode, name):
    image = picture.read(save(Image.new('RGB', (40, 30), 'white').convert(mode), name))
    assert image.mode == 'RGBA'
    assert min(image.getpixel((5, 5))) >= 250


def test_16_bit_grey_keeps_its_tones(save):
    image = Image.new('I;16', (3, 1))
    for x, v in enumerate((0, 32896, 65535)):
        image.putpixel((x, 0), v)
    read = picture.read(save(image))
    assert [read.getpixel((read.width * (2 * x + 1) // 6, 5))[0] for x in range(3)] == pytest.approx([0, 128, 255], abs=1)


def test_sideways_photo_is_turned_upright(save):
    exif = Image.Exif()
    exif[0x0112] = 6                                         # "turn 90 degrees clockwise to view"
    image = picture.read(save(halves((2000, 1000), 'red', 'blue'), 'a.jpg', exif=exif, quality=95))
    assert image.size == (1000, 2000)
    assert image.getpixel((500, 200))[0] > 200 and image.getpixel((500, 1800))[2] > 200


SVG = '<svg xmlns="http://www.w3.org/2000/svg" {}><rect width="10" height="10" fill="#ffd6e0"/></svg>'


@pytest.mark.parametrize('attributes', ['viewBox="0 0 10 10"', 'viewBox="0 0 10 10" width="5" height="5"'])
def test_svg_fills_the_grid(font, tmp_path, attributes):
    path = tmp_path / 'a.svg'
    path.write_text(SVG.format(attributes))
    cells = build_scene(2027, load(path, *EXACT), font).cells
    assert {c.fill for c in cells} == {'#ffd6e0'}


def test_very_tall_svg_draws(tmp_path):
    path = tmp_path / 'a.svg'
    path.write_text(SVG.format('viewBox="0 0 1 9000"'))
    assert max(picture.read(str(path)).size) <= picture.LONG_SIDE


def test_long_thin_picture_stays_small(save):
    assert max(picture.read(save(Image.new('RGB', (3000, 1)))).size) <= picture.LONG_SIDE


def test_paths(save, tmp_path, monkeypatch):
    """Absolute, under home, and from the project folder whatever the current folder is."""
    file = save(Image.new('RGB', (5, 5), 'white'))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.chdir(tmp_path)
    for path in (file, '~/picture.png', 'docs/preview.png'):
        assert picture.read(path).mode == 'RGBA'


# --- bad input --------------------------------------------------------------------------

@pytest.mark.parametrize('override', [
    'picture.fit="zoom"', 'picture.crop=[0,0,1]', 'picture.crop=[0.5,0,0.5,1]', 'picture.crop=[0,1,1,0]',
    'picture.crop=[0,0,1,1.1]', 'picture.crop=[-0.1,0,1,1]', 'picture.crop=["a",0,1,1]', 'picture.crop=[nan,0,1,1]',
    'picture.detail=2', 'picture.detail=-1', 'picture.detail=nan', 'picture.saturation=-1', 'picture.saturation=inf',
    'picture.saturation=nan', 'picture.lightness=[0.9,0.5]', 'picture.lightness=[0.5]', 'picture.lightness=[0,2]',
    'picture.lightness=["a","b"]', 'picture.background="blue"', 'picture.background="#zzzzzz"', 'picture.background=""',
    'picture.tiles=0', 'picture.tiles=17', 'picture.tiles=2.5', 'picture.tiles=-1', 'picture.mark_contrast=2', 'picture.mark_contrast=22', 'picture.mark_contrast=nan', 'picture.file="missing.png"',
    'picture.file="docs"', 'picture.file="missing.svg"', 'picture.file="~nobody_here/a.png"',
    'picture.file="~nobody_here/a.svg"'])
def test_bad_settings_are_reported_by_name(override):
    with pytest.raises(config.ConfigError, match='picture.' + override.split('=')[0].split('.')[1]):
        config.load(overrides=[override])


@pytest.mark.parametrize('override', ['lines.border_opacity=2', 'lines.border_opacity=nan', 'lines.border_color="red"',
                                      'lines.month_color="#12"', 'lines.frame_color="x"', 'labels.halo=-1',
                                      'labels.halo=inf', 'labels.halo=nan', 'legend.fill="navy"'])
def test_bad_night_settings_are_reported_by_name(override):
    with pytest.raises(config.ConfigError, match=override.split('=')[0]):
        config.load(overrides=[override])


@pytest.mark.parametrize('name, content', [
    ('a.png', b''), ('a.png', b'hello'), ('a.svg', b'hello'), ('a.svg', b'<html/>'),
    ('a.svg', b'<svg xmlns="http://www.w3.org/2000/svg"/>')])
def test_files_that_are_not_pictures(tmp_path, name, content):
    (tmp_path / name).write_bytes(content)
    with pytest.raises(config.ConfigError, match='picture.file'):
        load(tmp_path / name)


def test_half_a_file_is_reported(save, tmp_path):
    whole = (tmp_path / save(noise(4))).read_bytes()
    (tmp_path / 'half.png').write_bytes(whole[:len(whole) // 2])
    with pytest.raises(config.ConfigError, match='picture.file'):
        load(tmp_path / 'half.png')


def test_huge_picture_is_reported(save, monkeypatch):
    monkeypatch.setattr(Image, 'MAX_IMAGE_PIXELS', 100)
    with pytest.raises(config.ConfigError, match='picture.file'):
        load(save(noise(5)))


# --- text stays readable ----------------------------------------------------------------

DATES = ('my_dates.dates=[{date="02-28",text="Two lines of name"},{date="04-30",text="Month end"},'
         '{date="07-01",text="On a holiday"},{date="08-02",until="08-09",text="Trip"}]')
PICTURES = {'noise': noise(6), 'black': Image.new('RGB', (9, 9)), 'white': Image.new('RGB', (9, 9), 'white'),
            'red': Image.new('RGB', (9, 9), '#b32322'), 'navy': Image.new('RGB', (9, 9), '#0e2987'),
            'grey': Image.new('RGB', (9, 9), '#777777'), 'halves': halves((90, 60), 'black', 'white')}


def worst_contrast(cell, text, font):
    backgrounds = ink_backgrounds(cell.highlight, cell.rect, [text.glyphs], font) if cell.highlight \
        else [colors.parse(cell.fill)]
    return min(colors.contrast(colors.parse(text.color), bg) for bg in backgrounds)


def check_readable(scene, settings, font):
    for cell in scene.cells:
        for text in cell.texts:
            bar = 4.5 if text.color == settings.labels.color else 3
            assert worst_contrast(cell, text, font) >= bar, (cell.day_of_year, cell.fill, text.color)


@pytest.mark.parametrize('year', range(2026, 2031))
@pytest.mark.parametrize('name', PICTURES)
def test_text_reads_on_any_picture(font, save, name, year):
    s = load(save(PICTURES[name]), DATES)
    check_readable(build_scene(year, s, font), s, font)


@pytest.mark.parametrize('layers', [['england'], ['by_month'], ['iso_weeks'], ['square_cells']])
@pytest.mark.parametrize('name', ['noise', 'black', 'white'])
def test_text_reads_with_presets(font, save, name, layers):
    s = load(save(PICTURES[name]), DATES, layers=layers)
    check_readable(build_scene(2027, s, font), s, font)


@pytest.mark.parametrize('overrides', [
    ['highlight.text_color="auto"'], ['highlight.darkness=0'], ['highlight.days="month_start"'],
    ['labels.centre="none"'], ['picture.lightness=[0,0.3]'], ['picture.saturation=5'], ['picture.mark_contrast=21']])
def test_text_reads_with_other_settings(font, save, overrides):
    s = load(save(noise(7)), DATES, *overrides)
    check_readable(build_scene(2027, s, font), s, font)


def test_white_text_gets_dark_boxes(font, save):
    s = load(save(Image.new('RGB', (9, 9), 'white')), 'labels.color="#ffffff"', 'legend.fill="#000000"', 'holidays.country=""',
             'highlight.days="none"')
    check_readable(build_scene(2027, s, font), s, font)


def test_white_text_and_navy_names_are_reported(font, save):
    s = load(save(noise(8)), 'labels.color="#ffffff"', 'legend.fill="#000000"', 'holidays.country=""', 'highlight.days="none"',
             'my_dates.dates=[{date="07-12",text="Mum"}]')
    with pytest.raises(ValueError, match='2027-07-12'):
        build_scene(2027, s, font)


def test_black_corner_under_black_text_is_reported(font, save):
    s = load(save(noise(8)), 'highlight.darkness=1')
    with pytest.raises(ValueError, match='no shade of the picture .* 2027-01-31'):
        build_scene(2027, s, font)


def test_boxes_that_read_already_keep_their_colour(font, save):
    s = load(save(Image.new('RGB', (9, 9), PALE[1])), *EXACT, DATES)
    assert {c.fill for c in build_scene(2027, s, font).cells} == {'#c3f0ff'}


def test_mark_contrast_lifts_marked_days_alone(font, save):
    file = save(Image.new('RGB', (9, 9), '#3f93d1'))
    low, high = (build_scene(2027, load(file, *EXACT, f'picture.mark_contrast={c}',
                                        'my_dates.dates=[{date="07-12",text="Mum"}]'), font) for c in (3, 8))
    changed = [a.day_of_year for a, b in zip(low.cells, high.cells) if a.fill != b.fill]
    assert changed == [193]
    assert colors.contrast(colors.parse(high.cells[192].fill), colors.parse('#0e2987')) >= 8


def test_red_number_keeps_the_mark_bar(font, save):
    """A holiday's big red number asks for mark_contrast, as its name does, not the 4.5 of black numbers."""
    s = load(save(Image.new('RGB', (9, 9), '#3f93d1')), 'picture.mark_contrast=3')
    christmas = build_scene(2027, s, font).cells[358]
    assert 3 <= colors.contrast(colors.parse(christmas.fill), colors.parse(s.holidays.color)) < 3.3


def test_later_days_of_a_trip_keep_their_colour(font, save):
    """They carry no name, so they get no lift."""
    s = load(save(Image.new('RGB', (9, 9), '#3f93d1')), *EXACT, 'picture.mark_contrast=8',
             'my_dates.dates=[{date="07-12",until="07-14",text="Trip"}]')
    cells = build_scene(2027, s, font).cells
    assert cells[192].fill != cells[193].fill == cells[194].fill == cells[100].fill


def test_readable_picks_the_nearest_shade():
    assert picture.readable((0, 0, 0), lambda shade: True) == '#000000'
    assert picture.readable((0.5, 0.5, 0.5), lambda shade: False) is None
    assert picture.readable((0.9, 0.9, 0.9), lambda shade: colors.luminance(colors.parse(shade)) > 0.9) > '#e6e6e6'
    assert picture.readable((0.1, 0.1, 0.1), lambda shade: colors.luminance(colors.parse(shade)) < 0.005) < '#1a1a1a'


# --- tones and detail -------------------------------------------------------------------

def random_colors(n, seed=9):
    rng = random.Random(seed)
    return [(rng.random(), rng.random(), rng.random()) for _ in range(n)]


@pytest.mark.parametrize('saturation', [0, 1, 1.2, 3])
@pytest.mark.parametrize('lightness', [(0.6, 0.98), (0, 1), (0.5, 0.5), (0.2, 0.4)])
def test_tones_stay_inside_lightness(saturation, lightness):
    for color in picture.tone(random_colors(500), saturation, lightness):
        assert lightness[0] - 0.005 <= colors.to_oklab(color)[0] <= lightness[1] + 0.005


def test_tones_inside_stay_as_they_are():
    before = [colors.parse(c) for c in ('#ffd6e0', '#c3f0ff', '#fff3b0')]
    after = picture.tone(before, 1, (0.6, 1))
    assert [colors.to_hex(c) for c in after] == ['#ffd6e0', '#c3f0ff', '#fff3b0']


def test_plain_picture_stays_plain():
    """Faint noise never grows into a pattern."""
    greys = [((128 + d) / 255,) * 3 for d in (-2, -1, 0, 1, 2)] * 20
    tones = [colors.to_oklab(c)[0] for c in picture.tone(greys, 1.2, (0.6, 0.98))]
    before = [colors.to_oklab(c)[0] for c in greys]
    assert max(tones) - min(tones) <= max(before) - min(before) + 1e-6


def test_order_of_tones_is_kept():
    greys = [(v / 50,) * 3 for v in range(51)]
    tones = [colors.to_oklab(c)[0] for c in picture.tone(greys, 1, (0.6, 0.98))]
    assert all(b >= a - 1e-6 for a, b in zip(tones, tones[1:]))


def test_one_black_corner_does_not_flatten_the_rest():
    rest = [(0.3 + i / 200, 0.4, 0.7) for i in range(100)]
    alone = [colors.to_oklab(c)[0] for c in picture.tone(rest, 1, (0.6, 0.98))]
    beside = [colors.to_oklab(c)[0] for c in picture.tone([(0, 0, 0)] * 5 + rest, 1, (0.6, 0.98))[5:]]
    assert max(beside) - min(beside) >= 0.9 * (max(alone) - min(alone))


def test_saturation():
    chroma = [colors.to_oklch(picture.tone([(0.5, 0.6, 0.7)], s, (0, 1))[0])[1] for s in (0, 1, 1.5)]
    assert chroma[0] == pytest.approx(0, abs=1e-3) and chroma[2] == pytest.approx(1.5 * chroma[1], rel=0.02)


def test_detail_brings_out_a_thin_line():
    image = Image.new('RGB', (2100, 1800), '#74c6ea')
    image.paste('white', (1045, 0, 1060, 1800))               # 15 of the 100 px in column 10
    gaps = []
    for detail in (0, 0.5, 1):
        boxes = picture.sample(image, (0, 0, 2100, 1800), 21, 18, detail)
        gaps.append(math.dist(boxes[9][10], boxes[9][3]))
    assert gaps[0] < gaps[1] < gaps[2] and gaps[2] > 2 * gaps[0]


def test_detail_leaves_a_plain_picture_alone():
    boxes = picture.sample(Image.new('RGB', (500, 400), '#74c6ea'), (0, 0, 500, 400), 21, 18, 1)
    assert {colors.to_hex(c) for row in boxes for c in row} == {'#74c6ea'}


# --- small tiles --------------------------------------------------------------------------

def pale_noise(size, seed):
    rng = random.Random(seed)
    image = Image.new('RGB', size)
    image.putdata([rng.choice(PALE) for _ in range(size[0] * size[1])])
    return image


@pytest.mark.parametrize('year', [2027, 2028])
@pytest.mark.parametrize('n', [2, 3, 8, 16])
def test_each_tile_takes_its_own_pixel(font, save, year, n):
    image = pale_noise((21 * n, 18 * n), n)
    scene = build_scene(year, load(save(image), *EXACT, f'picture.tiles={n}'), font)
    x0, y0 = min(c.rect.x for c in scene.cells), min(c.rect.y for c in scene.cells)
    for cell in scene.cells:
        assert len(cell.tiles) == n * n
        for tile in cell.tiles:
            at = (round((tile.rect.x - x0) / tile.rect.w), round((tile.rect.y - y0) / tile.rect.h))
            assert max(abs(a - b) for a, b in zip(rgb(tile.fill), image.getpixel(at))) <= 1


def test_tiles_fill_their_box(font, save):
    for cell in build_scene(2027, load(save(noise(20)), 'picture.tiles=3'), font).cells:
        assert sum(t.rect.w * t.rect.h for t in cell.tiles) == pytest.approx(cell.rect.w * cell.rect.h)
        assert min(t.rect.x for t in cell.tiles) == pytest.approx(cell.rect.x)
        assert max(t.rect.y + t.rect.h for t in cell.tiles) == pytest.approx(cell.rect.y + cell.rect.h)


def test_no_tiles_by_default(font, save):
    assert not any(c.tiles for c in build_scene(2027, load(save(noise(21))), font).cells)
    assert not any(c.tiles for c in build_scene(2027, config.load(), font).cells)


@pytest.mark.parametrize('overrides', [[], ['holidays.country="GB"', 'holidays.subdivision="ENG"'],
                                       ['highlight.days="month_start"'], ['picture.mark_contrast=11'],
                                       ['picture.lightness=[0,1]', 'picture.saturation=3']])
@pytest.mark.parametrize('name', ['noise', 'black', 'white', 'red', 'halves'])
def test_text_reads_on_every_tile(font, save, name, overrides):
    s = load(save(PICTURES[name]), DATES, 'picture.tiles=4', *overrides)
    for cell in build_scene(2027, s, font).cells:
        assert cell.highlight is None
        for text in cell.texts:
            bar = 4.5 if text.color == s.labels.color else 3
            for tile in cell.tiles:
                assert colors.contrast(colors.parse(text.color), colors.parse(tile.fill)) >= bar, cell.day_of_year


def test_special_day_tiles_reach_the_mark_contrast(font, save):
    s = load(save(noise(22)), 'picture.tiles=4', 'picture.mark_contrast=11', 'holidays.country=""',
             'my_dates.dates=[{date="07-12",text="Mum"}]')
    cell = build_scene(2027, s, font).cells[192]
    assert min(colors.contrast(colors.parse(s.my_dates.color), colors.parse(t.fill)) for t in cell.tiles) >= 11


def test_month_end_tiles_darken_to_the_corner(font, save):
    file = save(Image.new('RGB', (9, 9), PALE[1]))
    cells = build_scene(2027, load(file, *EXACT, 'picture.tiles=4', 'highlight.days="month_end"',
                                   'highlight.darkness=0.15'), font).cells
    light = [colors.luminance(colors.parse(t.fill)) for t in cells[30].tiles]
    assert light[0] > light[5] > light[10] > light[15]
    assert {t.fill for t in cells[29].tiles} == {'#c3f0ff'}


def test_fill_under_the_tiles_is_their_average(font, save):
    cell = build_scene(2027, load(save(noise(23)), 'picture.tiles=4', 'picture.lightness=[0,1]'), font).cells[100]
    shades = [rgb(t.fill) for t in cell.tiles]
    assert rgb(cell.fill) == pytest.approx([sum(c) / 16 for c in zip(*shades)], abs=1)


def test_hopeless_tiles_are_reported(font, save):
    s = load(save(noise(24)), 'picture.tiles=4', 'labels.color="#ffffff"', 'legend.fill="#000000"', 'holidays.country=""',
             'my_dates.dates=[{date="07-12",text="Mum"}]')
    with pytest.raises(ValueError, match='2027-07-12'):
        build_scene(2027, s, font)


def test_tiles_print_without_seams(font, save):
    """Each box is half pale, half grey, over a fill in between. A seam in the pale half would show that fill."""
    image = Image.new('RGB', (42, 18), '#909090')
    for x in range(0, 42, 2):
        image.paste(PALE[0], (x, 0, x + 1, 18))
    s = load(save(image), *EXACT, 'picture.tiles=8', 'labels.centre="none"',
             'labels.top_left="none"', 'labels.top_right="none"')
    scene = build_scene(2027, s, font)
    png = render(to_svg(scene, font).encode(), 'png', 100, scene.width, scene.height)
    image, k = Image.open(BytesIO(png)).convert('RGB'), 100 / 72
    r, edge = scene.cells[100].rect, s.lines.month_divider
    box = image.crop([round(v * k) for v in (r.x + edge, r.y + edge, r.x + r.w / 2 - 3, r.y + r.h - edge)])
    assert all(abs(a - b) <= 1 for _, color in box.getcolors() for a, b in zip(color, PALE[0]))


def test_drawn_tiles_stay_inside_their_box(font, save):
    """The overlap that hides seams stops at the box edge."""
    scene = build_scene(2027, load(save(noise(25)), 'picture.tiles=2'), font)
    cell = scene.cells[200]
    group = _tiles([cell])[0]
    for x, y, w, h in re.findall(r'x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', group):
        assert float(x) + float(w) <= cell.rect.x + cell.rect.w + 0.01
        assert float(y) + float(h) <= cell.rect.y + cell.rect.h + 0.01


@pytest.mark.parametrize('size', ['36x48', '24x36'])
def test_tiles_at_other_sizes(font, save, size):
    s = load(save(noise(26)), 'picture.tiles=4', *cli.overrides_from(cli.parse_args(['2027', '--size', size])))
    assert {len(c.tiles) for c in build_scene(2027, s, font).cells} == {16}


# --- night posters: light text on a dark picture --------------------------------------------

NIGHT = ['picture.tiles=4', 'picture.lightness=[0.2,0.57]', 'picture.mark_contrast=7', 'labels.color="#ffffff"',
         'my_dates.color="#ffe27a"', 'my_dates.color_number=true', 'holidays.country=""', 'legend.fill="#061a3a"',
         'labels.halo=2.5', 'my_dates.dates=[{date="07-12",text="Mum"}]']


@pytest.mark.parametrize('name', PICTURES)
def test_light_text_reads_on_every_tile(font, save, name):
    s = load(save(PICTURES[name]), *NIGHT)
    for cell in build_scene(2027, s, font).cells:
        for text in cell.texts:
            bar = 4.5 if text.color == '#ffffff' else 7
            assert min(colors.contrast(colors.parse(text.color), colors.parse(t.fill)) for t in cell.tiles) >= bar


def test_groups_reach_the_mark_contrast_on_every_tile(font, save):
    s = load(save(noise(35)), *NIGHT, 'my_dates.groups={past={color="#ff8a73",label="Past"},next={color="#c6ff4d",label="Next"}}',
             'my_dates.dates=[{date="07-12",text="A",group="past"},{date="07-13",text="B",group="next"}]')
    cells = build_scene(2027, s, font).cells
    for cell, ink in ((cells[192], '#ff8a73'), (cells[193], '#c6ff4d')):
        assert [cell.texts[0].color, cell.texts[-1].color] == [ink, ink]
        assert min(colors.contrast(colors.parse(ink), colors.parse(t.fill)) for t in cell.tiles) >= 7


def test_help_tiles_that_hide_their_text_are_reported(save):
    file = save(noise(33))
    with pytest.raises(config.ConfigError, match='legend.fill: labels.color #ffffff is hard to read on #ffffff'):
        load(file, 'labels.color="#ffffff"')
    load(file, 'labels.color="#ffffff"', 'legend.fill="#061a3a"')
    load(file, 'labels.color="#ffffff"', 'overview.show=false', 'legend.show=false', 'key.show=false')


def test_readme_night_example_works(font, save, tmp_path):
    """Copied from the README, so it stays true."""
    readme = (config.ROOT / 'README.md').read_text()
    example = next(block for block in re.findall(r'```toml\n(.*?)```', readme, re.S) if 'border_opacity' in block)
    path = tmp_path / 'night.toml'
    path.write_text(example.replace('source/jellyfish.jpg', save(noise(34))))
    s = config.load([str(path)])
    for cell in build_scene(2027, s, font).cells:
        for text in cell.texts:
            assert min(colors.contrast(colors.parse(text.color), colors.parse(t.fill)) for t in cell.tiles) >= 4.5


def test_tiles_of_the_legend_take_the_fill(font, save):
    scene = build_scene(2027, load(save(noise(30)), *NIGHT), font)
    assert {tile.fill for tile in scene.legend} == {'#061a3a', scene.cells[0].fill}      # the tiles and the month-end sample


def test_marked_day_number_takes_its_colour(font, save):
    def number(*overrides):
        s = config.load(overrides=['my_dates.dates=[{date="07-12",text="Mum"},{date="12-25",text="Mum"}]', *overrides])
        cells = build_scene(2027, s, font).cells
        return [cells[i].texts[0].color for i in (192, 358)], s
    (plain, holiday), s = number()
    assert (plain, holiday) == (s.labels.color, s.holidays.color)
    (plain, holiday), s = number('my_dates.color_number=true')
    assert (plain, holiday) == (s.my_dates.color, s.holidays.color)      # a holiday stays red


def test_halo_is_darker_round_light_text_and_lighter_round_dark_text(font, save):
    file = save(Image.new('RGB', (9, 9), '#3f6f93'))
    for ink, darker in (('#ffffff', True), ('#000000', False)):
        s = load(file, *EXACT, f'labels.color="{ink}"', 'labels.halo=2', 'key.show=false', 'legend.show=false',
                 'overview.show=false')
        cell = build_scene(2027, s, font).cells[50]
        for text in cell.texts:
            color, width = text.halo
            assert width == 2
            assert (colors.luminance(colors.parse(color)) < colors.luminance(colors.parse(cell.fill))) is darker


def test_halo_reaches_its_width_at_every_text_size(font, save):
    """A glyph's stroke sits half outside its edge, so it is drawn twice as wide, before scaling."""
    svg = to_svg(build_scene(2027, load(save(noise(32)), *NIGHT), font), font)
    drawn = re.findall(r'stroke-width="([\d.]+)" transform="translate\([^)]*\) scale\(([\d.]+)\)"', svg)
    assert len({scale for _, scale in drawn}) >= 2
    assert all(float(width) * float(scale) == pytest.approx(5, rel=0.06) for width, scale in drawn)


def test_halo_draws_under_the_text(font, save):
    svg = to_svg(build_scene(2027, load(save(noise(31)), *NIGHT), font), font)
    last_halo = svg.rindex('stroke-opacity="0.75"')
    assert last_halo < svg.index('<g fill="#ffffff"><use')


def test_no_halo_by_default(font):
    scene = build_scene(2027, config.load(), font)
    assert all(text.halo is None for cell in scene.cells for text in cell.texts)
    assert 'stroke-opacity' not in to_svg(scene, font)


def test_line_colours(font):
    s = config.load(overrides=['lines.border_color="#111111"', 'lines.border_opacity=0.3', 'lines.month_color="#222222"',
                               'lines.frame_color="#333333"'])
    svg = to_svg(build_scene(2027, s, font), font)
    assert 'stroke="#111111" stroke-width="9" stroke-opacity="0.3"' in svg
    assert 'stroke="#222222" stroke-width="15"' in svg and 'stop-color="#222222"' in svg
    assert 'fill="#333333" fill-rule="evenodd"' in svg


def test_line_colours_follow_the_main_colour(font):
    svg = to_svg(build_scene(2027, config.load(overrides=['lines.color="#123456"']), font), font)
    assert 'stroke="#123456" stroke-width="9"' in svg and 'stroke="#123456" stroke-width="15"' in svg
    assert 'fill="#123456" fill-rule="evenodd"' in svg


# --- the rest of the poster -------------------------------------------------------------

def test_no_picture_changes_nothing(font):
    plain = to_svg(build_scene(2027, config.load(), font), font)
    tuned = config.load(overrides=['picture.detail=1', 'picture.saturation=3', 'picture.fit="contain"'])
    assert to_svg(build_scene(2027, tuned, font), font) == plain


def test_picture_replaces_the_other_colours(font, save):
    """A short palette is an error without a picture. With one, it goes unused."""
    s = load(save(Image.new('RGB', (9, 9), PALE[0])), *EXACT, 'colors.palette=["#000000"]', 'colors.by="month"')
    assert {c.fill for c in build_scene(2027, s, font).cells} == {'#ffd6e0'}


def test_key_sample_follows_the_first_day(font, save):
    s = load(save(noise(10)))
    scene = build_scene(2027, s, font)
    assert scene.legend[-1].fill == scene.cells[0].fill


def test_white_tiles_stay_white(font, save):
    scene = build_scene(2027, load(save(Image.new('RGB', (9, 9)))), font)
    assert {tile.fill for tile in scene.legend[:3]} == {'#ffffff'}


def test_same_picture_same_poster(font, save):
    s = load(save(noise(11)))
    assert to_svg(build_scene(2027, s, font), font) == to_svg(build_scene(2027, s, font), font)


def test_command_line_makes_every_file(save, tmp_path):
    cli.main(['2027', '--set', f'picture.file="{save(noise(12))}"', '--dpi', '5', '--out', str(tmp_path / 'out')])
    assert sorted(p.suffix for p in (tmp_path / 'out').iterdir()) == ['.pdf', '.png', '.svg']
    with Image.open(tmp_path / 'out' / '2027_Yearly_Calendar.png') as image:
        assert image.size == (300, 200)


def test_command_line_reports_a_bad_picture(capsys):
    with pytest.raises(SystemExit, match='picture.file'):
        cli.main(['2027', '--set', 'picture.file="missing.png"'])
