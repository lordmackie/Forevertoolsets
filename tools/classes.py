"""The class and spec tables for the Python tools, read from tools/data/classes.json (their one hand-written source).

The copies in site/gear/rank.js, site/calc/index.html and addon/ForeverToolset/Ranking.lua stay inline, because each
tool folder is published on its own; `node tools/classes_check.mjs` fails if any of them differs from the JSON.
Class names are capitalized ('Warrior'); callers that use lower-case names lower-case them where they use them.
"""
import json
import os

DATA = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'classes.json'), encoding='utf-8'))
CLASSES = DATA['classes']
SPECS = DATA['specs']          # in DPS Charts order: {key: {cls, label, role, hands}}; role is the Gear Finder role

CLASS_BIT = {c: v['bit'] for c, v in CLASSES.items()}
# ---- what each class can use (Classic proficiencies) ----
MELEE = {c: {'oneHand': v['oneHand'], 'twoHand': v['twoHand']} for c, v in CLASSES.items()}
RANGED_OK = {c: v['ranged'] for c, v in CLASSES.items() if v['ranged']}
RELIC = {c: v['relic'] for c, v in CLASSES.items() if v['relic']}
SHIELD = {c for c, v in CLASSES.items() if v['shield']}
DUAL = {c for c, v in CLASSES.items() if v['dual']}
# Hunters: their melee weapon is mostly a stat stick, so compare a two-hander with a pair of one-handers
PAIR_OR_2H = {c for c, v in CLASSES.items() if v['pairOr2h']}
# specs that fight with two one-handers: their #1 and #2 weapons are worn together and the Off Hand row is not used
DUAL_SPECS = {k for k, s in SPECS.items() if s['hands'] == 'dual'}
# specs built around a two-handed weapon: never an off-hand
TWOHAND_SPECS = {k for k, s in SPECS.items() if s['hands'] == 'two'}


def armor_tiers(cls, L):
    """The armor types the class wears at level L, best first."""
    a = CLASSES[cls]['armor']
    return list(a['from40'] if L >= 40 else a['below40'])


def armor_ok(cls, typ, L):
    """Can the class wear this armor type at level L? Only Leather, Mail and Plate are limited; anything else
    (no type, Cloth, Miscellaneous) everyone can wear."""
    return typ not in ('Leather', 'Mail', 'Plate') or typ in armor_tiers(cls, L)
