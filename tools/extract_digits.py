"""One-off: turn Inter's digits into outlines for every number on the calendar.

'regular' (wght 400) or 'medium' (wght 500) draws the day numbers. 'bold' (wght 700) draws weekend
numbers and the title. Each set holds the digits, the comma, the space and the letters of Jan to Dec.
Inter's digits stand at cap height, so labels.centre_size and the other sizes in calendar.toml
measure the digits' height.

Usage:
    .venv/bin/python tools/extract_digits.py Inter[opsz,wght].ttf assets/digits.json
"""
import sys

from extract_letters import UNITS, instance, outlines, write

CHARS = ' ,0123456789' + ''.join(sorted(set('JanFebMarAprMayJunJulAugSepOctNovDec')))
WEIGHTS = {'regular': 400, 'medium': 500, 'bold': 700}


def main(ttf_path, out_path):
    weights = ', '.join(f'{name} wght {weight}' for name, weight in WEIGHTS.items())
    sets = {name: outlines(instance(ttf_path, weight), CHARS) for name, weight in WEIGHTS.items()}
    write({'source': f'Inter (SIL Open Font License 1.1), {weights}, opsz 14', 'units': UNITS, **sets}, out_path)
    print(f'wrote {out_path}: {len(CHARS)} glyphs in {", ".join(WEIGHTS)}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
