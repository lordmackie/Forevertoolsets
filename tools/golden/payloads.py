"""Deterministic Build Calculator payloads for golden tests: every class/role x levels x talent presets x gear presets.

Payload shape is what site/calc/index.html calculate() sends: {cls, role, talents: {name: rank}, gear: [{slot, equip, type, stats, speed}]}.
Adapted from research_notes/Python model port review/artifacts/bench.py.
"""
import json, os, random, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from items import C, gear_entry     # calc items.json rows, read by field name
SITE = os.path.join(ROOT, 'site', 'calc')
TD = json.load(open(os.path.join(SITE, 'talents.json')))['classes']
ITEMS = json.load(open(os.path.join(SITE, 'items.json')))
BY_EQUIP = {}
for _it in ITEMS:
    BY_EQUIP.setdefault(_it[C.equip], []).append(_it)

CLASS_BIT = dict(warrior=1, paladin=2, hunter=4, rogue=8, priest=16, shaman=32, mage=64, warlock=128, druid=256)
MELEE = {'warrior': {'oneHand': ['Axe', 'Mace', 'Sword', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Axe', 'Mace', 'Sword', 'Polearm', 'Staff']},
         'paladin': {'oneHand': ['Axe', 'Mace', 'Sword', 'Miscellaneous'], 'twoHand': ['Axe', 'Mace', 'Sword', 'Polearm']},
         'hunter': {'oneHand': ['Axe', 'Sword', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Axe', 'Sword', 'Polearm', 'Staff']},
         'rogue': {'oneHand': ['Sword', 'Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': []},
         'priest': {'oneHand': ['Mace', 'Dagger', 'Miscellaneous'], 'twoHand': ['Staff']},
         'shaman': {'oneHand': ['Axe', 'Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Axe', 'Mace', 'Staff']},
         'mage': {'oneHand': ['Sword', 'Dagger', 'Miscellaneous'], 'twoHand': ['Staff']},
         'warlock': {'oneHand': ['Sword', 'Dagger', 'Miscellaneous'], 'twoHand': ['Staff']},
         'druid': {'oneHand': ['Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Mace', 'Staff']}}
RANGED_OK = dict(warrior=['Bow', 'Gun', 'Crossbow', 'Thrown'], hunter=['Bow', 'Gun', 'Crossbow', 'Thrown'], rogue=['Bow', 'Gun', 'Crossbow', 'Thrown'],
              priest=['Wand'], mage=['Wand'], warlock=['Wand'])
RELIC = dict(paladin='Libram', shaman='Totem', druid='Idol')
SHIELD = {'warrior', 'paladin', 'shaman'}
DUAL = {'warrior', 'rogue', 'hunter'}
W = {'caster': dict(intellect=1, spirit=.4, stamina=.3, spell_power=1.3, spell_damage=1.3, fire_damage=.6, frost_damage=.6, shadow_damage=.6,
                    arcane_damage=.4, nature_damage=.4, holy_damage=.3, spell_healing=.5, crit=12, hit=12, mp5=2),
     'melee': dict(strength=1, agility=1.1, stamina=.3, attack_power=.5, crit=15, hit=15, weapon_dps=12, haste=10),
     'hunter': dict(agility=1.3, stamina=.3, attack_power=.5, ranged_attack_power=.5, crit=15, hit=15, intellect=.3, ranged_dps=12, weapon_dps=4),
     'tank': dict(stamina=1.5, armor=.08, defense=1.5, strength=.7, agility=.7, dodge=10, parry=10, block=.5, weapon_dps=8, hit=8),
     'healer': dict(intellect=1, spirit=.6, stamina=.3, spell_healing=1.2, spell_power=1.2, mp5=3, crit=8)}

# class, role, primary tree, secondary tree, gear archetype, two-hander?
CASES = [('Warrior', 'dps', 0, 1, 'melee', True), ('Warrior', 'dps', 1, 0, 'melee', False), ('Warrior', 'tank', 2, 0, 'tank', False),
         ('Paladin', 'dps', 2, 0, 'melee', True), ('Paladin', 'tank', 1, 0, 'tank', False), ('Paladin', 'heal', 0, 1, 'healer', False),
         ('Hunter', 'dps', 0, 1, 'hunter', True), ('Hunter', 'dps', 2, 1, 'hunter', True),
         ('Rogue', 'dps', 1, 0, 'melee', False), ('Rogue', 'dps', 0, 1, 'melee', False),
         ('Priest', 'dps', 2, 0, 'caster', None), ('Priest', 'heal', 1, 0, 'healer', None), ('Priest', 'heal', 0, 1, 'healer', None),
         ('Shaman', 'dps', 0, 2, 'caster', None), ('Shaman', 'dps', 1, 0, 'melee', True), ('Shaman', 'tank', 1, 0, 'tank', False), ('Shaman', 'heal', 2, 0, 'healer', None),
         ('Mage', 'dps', 0, 1, 'caster', None), ('Mage', 'dps', 1, 0, 'caster', None), ('Mage', 'dps', 2, 0, 'caster', None),
         ('Warlock', 'dps', 0, 1, 'caster', None), ('Warlock', 'dps', 1, 0, 'caster', None), ('Warlock', 'dps', 2, 0, 'caster', None),
         ('Druid', 'dps', 0, 2, 'caster', None), ('Druid', 'dps', 1, 2, 'melee', True), ('Druid', 'tank', 1, 2, 'tank', True), ('Druid', 'heal', 2, 0, 'healer', None)]
LEVELS = [9, 10, 11, 12, 15, 20, 25, 30, 35, 40, 45, 50, 55, 58, 60]


def armor_ok(c, ty, L):
    if not ty or ty in ('Cloth', 'Miscellaneous'): return True
    if ty == 'Leather': return c not in ('priest', 'mage', 'warlock')
    if ty == 'Mail': return c in ('warrior', 'paladin') or (c in ('hunter', 'shaman') and L >= 40)
    if ty == 'Plate': return c in ('warrior', 'paladin') and L >= 40
    return True


def score(it, arch):
    return sum(W[arch].get(k, 0) * v for k, v in it[C.stats].items())


def pick_gear(c, L, arch, two_hand=None):
    def ok(eq):
        return [it for it in BY_EQUIP.get(eq, []) if it[C.req] <= L and not (it[C.mask] and not it[C.mask] & CLASS_BIT[c])]
    best = lambda cands: max(cands, key=lambda it: (score(it, arch), -it[C.id])) if cands else None
    gear = []
    def add(slot, it):
        if it: gear.append(gear_entry(it, C, slot))
    for sl in ['Head', 'Shoulder', 'Chest', 'Wrist', 'Hands', 'Waist', 'Legs', 'Feet']:
        add(sl, best([it for it in ok(sl) if armor_ok(c, it[C.type], L)]))
    for sl in ['Neck', 'Back']: add(sl, best(ok(sl)))
    for it in sorted(ok('Finger'), key=lambda it: (-score(it, arch), it[C.id]))[:2]: add('Finger', it)
    for it in sorted(ok('Trinket'), key=lambda it: (-score(it, arch), it[C.id]))[:2]: add('Trinket', it)
    one = [it for it in ok('Main Hand') + ok('One-Hand') if it[C.type] in MELEE[c]['oneHand']]
    two = [it for it in ok('Two-Hand') if it[C.type] in MELEE[c]['twoHand']]
    if two_hand is True: mh = best(two) or best(one)
    elif two_hand is False: mh = best(one) or best(two)
    else: mh = best(one + two)
    add('Main Hand', mh)
    if mh and mh[C.equip] != 'Two-Hand':
        if arch == 'tank' and c in SHIELD: add('Off Hand', best(ok('Off Hand (Shield)')))
        elif c in DUAL and arch in ('melee', 'hunter'):
            add('Off Hand', best([it for it in one if it is not mh and it[C.equip] == 'One-Hand'] + [it for it in ok('Off Hand (Weapon)') if it[C.type] in MELEE[c]['oneHand']]))
        elif arch in ('caster', 'healer'): add('Off Hand', best(ok('Held In Off-hand')))
        elif c in SHIELD: add('Off Hand', best(ok('Off Hand (Shield)')))
    if c in RELIC: add('Ranged', best([it for it in ok('Relic') if it[C.type] == RELIC[c]]))
    elif c in RANGED_OK: add('Ranged', best([it for it in ok('Ranged') + ok('Thrown') if it[C.type] in RANGED_OK[c]]))
    return gear


def talents_fill(c, order, points):
    """Fill trees in `order` top-down (row, then column), respecting row gates and prerequisites."""
    out = {}
    def fill(ti, budget):
        spent = 0
        for t in sorted(TD[c][ti]['talents'], key=lambda t: (t['r'], t['c'])):
            if budget <= 0: break
            if spent < 5 * t['r']: break
            if t['p'] and out.get(t['p'][0], 0) < t['p'][1]: continue
            k = min(t['m'], budget); out[t['n']] = k; spent += k; budget -= k
        return budget
    left = points
    for ti in list(order) + [i for i in range(3) if i not in order]:
        if left > 0: left = fill(ti, left)
    return out


def talents_random(c, points, rng):
    """A random legal build: one point at a time on any talent whose row gate and prerequisite are met."""
    out, tree_pts = {}, [0, 0, 0]
    for _ in range(points):
        cands = [(ti, t) for ti in range(3) for t in TD[c][ti]['talents']
                 if out.get(t['n'], 0) < t['m'] and tree_pts[ti] >= 5 * t['r'] and not (t['p'] and out.get(t['p'][0], 0) < t['p'][1])]
        if not cands: break
        ti, t = rng.choice(cands)
        out[t['n']] = out.get(t['n'], 0) + 1; tree_pts[ti] += 1
    return out


def talents_illegal(c, points, rng):
    """Points anywhere, ignoring gates (the engine doesn't enforce trees)."""
    out = {}
    allt = [t for ti in range(3) for t in TD[c][ti]['talents']]
    for _ in range(points):
        t = rng.choice(allt)
        if out.get(t['n'], 0) < t['m']: out[t['n']] = out.get(t['n'], 0) + 1
    return out


def build():
    """[(id, payload)] in a fixed order."""
    out, gear_cache = [], {}
    def gear(c, L, arch, two):
        k = (c, L, arch, two)
        if k not in gear_cache: gear_cache[k] = pick_gear(c, L, arch, two)
        return gear_cache[k]
    for ci, (cls, role, tr, tr2, arch, two) in enumerate(CASES):
        c = cls.lower()
        for L in LEVELS:
            rng = random.Random(f'{ci}-{L}')
            pts = L - 9
            tal_sets = [('fill', talents_fill(c, [tr, tr2], pts)), ('second', talents_fill(c, [tr2, tr], pts)),
                        ('rand1', talents_random(c, pts, rng)), ('rand2', talents_random(c, pts, rng))]
            full = gear(c, L, arch, two)
            subset = [g for g in full if rng.random() > 0.4]
            alt = gear(c, L, arch, (not two) if two is not None else True)
            gear_sets = [('best', full), ('none', []), ('subset', subset), ('alt', alt)]
            for tn, tal in tal_sets:
                for gn, g in gear_sets:
                    if tn != 'fill' and gn == 'alt': continue
                    out.append((f'{cls}/{role}/{tr}/L{L}/{tn}/{gn}', dict(cls=cls, role=role, talents=tal, gear=g)))
            if L in (20, 40, 60):
                out.append((f'{cls}/{role}/{tr}/L{L}/illegal/best', dict(cls=cls, role=role, talents=talents_illegal(c, pts, rng), gear=full)))
    return out
