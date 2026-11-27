"""Item rows: the names of their fields, and what the Python tools do with a row.

Items stay compact arrays on disk, in two layouts (tools/data/item_fields.json lists both):
    G: site/gear/data.json's items, the 'gear' layout (the Gear Finder, rank.js, the addon generator, these tools)
    C: site/calc/items.json, the 'calc' layout (the Build Calculator)
Code reads a row by name, never by number: it[G.ilvl], row[C.stats]. G.speed is present only on weapons (other
gear rows end at G.needs); C.speed is 0 on non-weapons. The JS copies of the lists (GearRank.F in site/gear/rank.js,
IF in site/calc/index.html) are checked against the same file by node tools/item_fields_check.mjs.
"""
import json
import os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'item_fields.json')
LAYOUTS = json.load(open(_PATH, encoding='utf-8'))['layouts']


class Layout:
    """One layout's field positions as attributes (G.name == 0, ...), plus the ordered names."""
    def __init__(self, names):
        self.fields = tuple(names)
        for i, n in enumerate(names): setattr(self, n, i)

    def __repr__(self): return f'Layout{self.fields}'


G = Layout(LAYOUTS['gear']['fields'])
C = Layout(LAYOUTS['calc']['fields'])


def speed_of(it):
    """A gear row's weapon speed in seconds, or None if it has none (rank.js's speedOf)."""
    return float(it[G.speed]) if len(it) > G.speed else None


def sig_of(it):
    """A gear row's signature (equip, type, speed, sorted stats): Alliance/Horde twins and copies match (rank.js's sigOf)."""
    return (it[G.equip], it[G.type], speed_of(it), tuple(sorted(it[G.stats].items())))


def gear_entry(row, layout, slot):
    """An item row (layout G or C) as one entry of the model's gear list, {slot, equip, type, stats, speed}: what
    engine.gear_profile reads and site/calc/index.html's calculate() sends. slot is the calculator's slot; only
    'Main Hand', 'Off Hand' and 'Ranged' change how the item counts, any other slot just adds its stats. speed is 0
    on items without one. stats is a copy, so the caller may change it."""
    speed = (speed_of(row) or 0) if layout is G else row[C.speed]
    return dict(slot=slot, equip=row[layout.equip], type=row[layout.type], stats=dict(row[layout.stats]), speed=speed)


def _ints(stats):                                 # calc items.json writes whole numbers as ints
    return {k: (int(v) if float(v) == int(v) else v) for k, v in stats.items()}


def copy_to_calc(r, c):
    """Copy the fields Wowhead's tooltip refreshes from gear row r into the same item's calc row c."""
    c[C.req], c[C.quality], c[C.stats] = r[G.req], r[G.quality], _ints(r[G.stats])
    c[C.speed] = r[G.speed] if len(r) > G.speed else 0
    c[C.ilvl], c[C.statsText] = r[G.ilvl], r[G.statsText]
