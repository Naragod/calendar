# Yearly calendar

This tool draws a wall calendar for any year. All 365 days sit in one grid, on a poster 60 × 40 in (152 × 102 cm).

![The 2027 poster. 365 day boxes shift from blue to green to orange to purple. Holidays show in red.](docs/preview.png)

Each run makes three files:

- a PNG, 18000 × 12000 px at 300 dpi
- a PDF that stays sharp at any size
- an SVG you can edit

After the [setup steps](#set-up), run it from the repo folder:

```sh
.venv/bin/yearly_calendar 2027
```

Each year gets its own folder in `output/`. Test runs go in folders of their own, so the print files stay safe:

```
output/
└── 2027/
    ├── 2027_Yearly_Calendar.pdf      the file to print
    ├── 2027_Yearly_Calendar.png
    ├── 2027_Yearly_Calendar.svg      the file to edit
    ├── previews/                     runs with --preview
    └── variants/
        └── by_month/                 runs with --preset, --config or --set
```

[`docs/design.md`](docs/design.md) explains why the poster looks the way it does.

## Commands

| Goal | Command |
|---|---|
| Make two years | `.venv/bin/yearly_calendar 2027 2028` |
| Take a quick look | `.venv/bin/yearly_calendar 2027 --preview` |
| Try a preset | `.venv/bin/yearly_calendar 2027 --preset by_month` |
| Change one setting | `.venv/bin/yearly_calendar 2027 --set grid.cell_width=180` |
| Use your own settings file | `.venv/bin/yearly_calendar 2027 --config my_settings.toml` |
| Save to another folder | `.venv/bin/yearly_calendar 2027 --out ~/Downloads` |
| Print at another size | `.venv/bin/yearly_calendar 2027 --size 24x36` |

Leap years work too. In 2028 the grid grows to 366 boxes.

## Holidays and your own dates

Public holidays print in red. The day number turns red. The name sits at the bottom, centred. The poster shows Ontario's holidays by default. For England's, use the preset:

```sh
.venv/bin/yearly_calendar 2027 --preset england
```

The dates come from the [`holidays`](https://github.com/vacanza/holidays) package. It covers about 200 countries and their regions. Its README lists the codes. Pick a place in your settings file:

```toml
[holidays]
country = "GB"            # "" turns holidays off
subdivision = "ENG"       # "" for the whole country
observed = true           # when a holiday falls on a weekend, also mark the weekday off
label = "England bank holiday"    # the holiday line in the white tiles
```

A long name wraps onto a second line. A longer one shrinks to fit two lines. Give it a shorter name:

```toml
names = { "Thanksgiving Day" = "Thanksgiving" }
```

Your own dates print in navy:

```toml
[my_dates]
dates = [
  { date = "07-12", text = "Mum" },                                    # every year
  { date = "2027-08-02", until = "2027-08-09", text = "Japan trip" },  # one trip
]
label = "Your dates"    # their line in the white tiles
```

Dates can come in groups, each with its own colour and line in the white tiles:

```toml
[my_dates]
color_number = true     # the big number takes the colour too
groups = { past = { color = "#7a1f5c", label = "Past" }, next = { color = "#0b5d1e", label = "Upcoming" } }
dates = [
  { date = "2027-03-14", text = "Race day", group = "next" },
  { date = "07-12", text = "Moved in", group = "past" },
]
```

You pick the group. The poster stays the same as time goes by.

## Draw a picture

Give the poster a photo or a drawing. Each day box takes one colour from it. For more detail, split each box into small tiles with `tiles`:

```sh
.venv/bin/yearly_calendar 2027 --set picture.file=~/Pictures/jellyfish.jpg
```

PNG, JPG, WebP and SVG files work. To tune the picture, put these lines in your settings file:

```toml
[picture]
file = "source/jellyfish.jpg"   # from the project folder
tiles = 4                       # 4 x 4 small tiles in each day, for a sharper picture. 1 to 16
crop = [0, 0, 1, 0.6]           # use the top 60%: left, top, right, bottom
fit = "cover"                   # or "contain" to show it all, "stretch" to bend it to the grid
detail = 0.8                    # 0 to 1. Higher keeps thin lines
saturation = 1.5                # above 1: stronger colours
lightness = [0.6, 1]            # the darkest and lightest tone
mark_contrast = 4.5             # 3 or more. Higher makes holidays and your dates stand out
```

Text stays easy to read. A box gets lighter or darker where its text asks for it.

The grid is 21 boxes wide and 18 tall. With one colour per box, big shapes work best. A photo looks good from `tiles = 4` up. A thin `lines.cell_border`, like 4, lets more of it show. The year and the white tiles cover the top left.

For a night look, go dark with light text:

```toml
[picture]
file = "source/jellyfish.jpg"
tiles = 4
lightness = [0.2, 0.57]         # dark enough for white numbers

[labels]
color = "#ffffff"
halo = 2.5                      # a soft dark edge around text

[lines]
color = "#e8f6ff"               # month lines
border_color = "#9fd8ff"        # day lines
border_opacity = 0.3            # see-through
frame_color = "#061a3a"

[legend]
fill = "#061a3a"                # the white tiles turn dark too

[my_dates]
color = "#ffe27a"               # gold names
color_number = true             # gold numbers to match

[holidays]
color = "#ff9d9d"               # a light red. The usual red is too dark here
```

To draw each box yourself, make a picture of 21 × 18 px. These lines keep your colours:

```toml
[picture]
file = "source/drawing.png"
fit = "stretch"
detail = 0
saturation = 1
lightness = [0, 1]
mark_contrast = 3
```

## Change the look

`calendar.toml` holds every setting, with a note on each line. Lengths are in points: 72 pt = 1 inch.

Your own file lists the lines you want to change:

```toml
# my_settings.toml
[grid]
cell_width = 180

[[colors.stops]]
at = "01-01"
color = "#ffd6e0"

[[colors.stops]]
at = "12-31"
color = "#c3f0ff"
```

| To change | Edit |
|---|---|
| The colours | `[[colors.stops]]`: a colour at a date (`"MM-DD"`) |
| A picture in the boxes | `[picture]` |
| How often the colour shifts | `colors.by`: `"day"`, `"week"` or `"month"` |
| Box size | `grid.cell_width`, `grid.cell_height` |
| Boxes in each row | `grid.columns` |
| The steps at the top left | `grid.staircase` |
| Line colours | `lines.border_color`, `lines.border_opacity`, `lines.month_color`, `lines.frame_color` |
| A soft edge around text | `labels.halo` |
| Line widths | `lines.cell_border`, `lines.frame`, `lines.month_divider` |
| The dark corner on each month's last day | `[highlight]` |
| What each corner shows | `labels.centre`, `labels.top_left`, `labels.top_right`. `"month_name"` shows Oct. `"day_and_month"` shows 1 Oct on each first |
| Thicker weekday numbers | `labels.weight = "medium"` |
| Where holiday and your-date names sit | `labels.name_align`: `"left"` or `"centre"` |
| How weeks are counted | `labels.week_numbering`: `"blocks"` or `"iso"` |
| Bold weekends | `weekends.bold` |
| The white tiles | `overview.show`, `legend.show`, `key.show` |
| The title | `[title]` |
| A logo by the title | `[logo]` |
| Poster size | `--size 24x36`, or `page.width`, `page.height` and `page.fit` |

### Add a logo

A logo sits beside the year. Its top lines up with the top of the digits. Set `position = "above"` to stand it over the year. Give it an SVG file with a `viewBox`:

```toml
[logo]
file = "source/logo.svg"    # from the project folder
height = 28                 # points. The width keeps the logo's shape
```

A tall logo runs into the grid. The run stops and says so. On the 60 × 40 in poster, 28 pt fits.

### Print at any size

`--size` takes the poster size in inches. The long side runs across, so `24x36` and `36x24` give the same poster:

```sh
.venv/bin/yearly_calendar 2027 --size 36x48
```

The boxes stretch to the page's shape. Then the whole poster shrinks or grows to fill the page, text and lines too. Each size gets its own folder, like `output/2027/variants/36x48/`.

The same works in a settings file:

```toml
[page]
width = "48in"
height = "36in"
fit = true
```

## Presets

A preset is a small settings file in `presets/`. Repeat `--preset` to use more than one.

| Preset | What it does |
|---|---|
| `original_exact` | Uses the 2026 poster's hand-picked colours |
| `by_month` | Gives each month one colour |
| `iso_weeks` | Counts weeks from Monday to Sunday |
| `square_cells` | Draws square boxes with thinner lines |
| `england` | Shows England's bank holidays |

## Folders

| Folder | What is in it |
|---|---|
| `src/yearly_calendar/` | The code |
| `assets/` | Number and letter shapes from the font Inter |
| `tools/` | The scripts that made those shapes |
| `presets/` | Ready-made settings |
| `tests/` | The tests |
| `docs/` | The preview, the design notes and the writing rules |

## Set up

The tool runs on Python 3.11 or newer. It uses the Cairo library to draw.

```sh
git clone https://github.com/Naragod/calendar.git
cd calendar
brew install cairo                # Debian or Ubuntu: sudo apt install libcairo2
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest
```

Install with `-e`. The tool reads its settings and shapes from the repo folder.

## License

The code uses the [MIT License](LICENSE). The shapes in `assets/` come from [Inter](https://github.com/rsms/inter), under the [SIL Open Font License 1.1](assets/Inter-OFL.txt).
