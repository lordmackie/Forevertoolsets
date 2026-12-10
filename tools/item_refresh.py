"""Refresh the Gear Finder's and the calculator's items from Wowhead's live WoW Forever tooltips.

    python tools/item_refresh.py fetch   [--ids 1,2,...] [--cache DIR]       download tooltips (cached; --force refetches)
    python tools/item_refresh.py compare [--ids ...] [--cache DIR] [--out report.json] [--req-gone 1,2,...]
                                                     what Wowhead shows now that our data doesn't (no files change)
    python tools/item_refresh.py apply   --ids 1,2,... | --all [--cache DIR] [--req-gone 1,2,...]
                                                     write those items' new values into site/gear/data.json and
                                                     site/calc/items.json (every other byte stays the same), and
                                                     their unique-equipped groups into data.json; with --all,
                                                     stamp data.json's 'pulled' with today's date
                                                     (--ids checks only those items, so it leaves the stamp)

The tooltip API (https://nether.wowhead.com/forever/tooltip/item/<id>) gives each item's name, item level, required
level, class restriction, quality, armor, stats, weapon damage and speed. Those are the fields this script refreshes,
in both data.json's items and calc's items.json: name, ilvl, req, mask, statsText, quality, stats, speed (field names:
tools/items.py). Slot, type, source, faction and profession are not refreshed (the tooltip doesn't carry the source,
and the rest doesn't change with patches). New items aren't added; compare lists the IDs it can't find.

Unique-equipped groups: a ring's or trinket's "Unique-Equipped: <group> (1)" line goes into data.json's top-level
'unique' map ({group: [item ids]}). A character wears one item of a group, so the Gear Finder never shows two of them
as the #1 and #2 rings or trinkets (rank.js). compare lists the items whose group differs, and apply writes them. A
group that allows more than one item is not modeled and is left out. Plain "Unique" (one copy of that item) is not a
group.

Required levels: about 2,000 quest rewards have a level from their quest that the tooltip never shows, so a tooltip
without one doesn't mean it was removed, and such rows keep theirs. A level counts as removed (a hotfix took it away)
when the tooltip shows none but the copy it replaced did: 'fetch --force' keeps the replaced tooltip as <id>.prev.json
when Wowhead's changed (a copy with a level isn't replaced by one without, so a later change doesn't lose it). For a
removal older than the cache, name the items with --req-gone in compare and apply (Blizzard's notes say so).
A removed level becomes item level - 5 (at least 1), or 60 above item level 60 (raid and other level-60 gear),
marked "(est.)" (flags bit 1), the Gear Finder's rule for items without one; a level already marked "(est.)" is kept.

The parser is checked by compare itself: on an item Wowhead hasn't changed, it must rebuild exactly our fields.
'compare' reports, per item, which fields differ and how, plus a count of items that rebuild exactly.
Written Nov 25, 2026. The original pipeline that built the items (from Wowhead's item lists, Nov 19) isn't in the
repo; its raw pull is E:\\Claude\\Forever Tool Set\\wowhead-forever-gear.json.
"""
import concurrent.futures as cf
import json, os, re, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from items import G, C, copy_to_calc
from classes import CLASS_BIT

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEAR = os.path.join(ROOT, 'site/gear/data.json')
CALC = os.path.join(ROOT, 'site/calc/items.json')
URL = 'https://nether.wowhead.com/forever/tooltip/item/{}'


# ---------- fetching ----------

def cache_path(cache, iid, prev=False):
    return os.path.join(cache, f'{iid}.prev.json' if prev else f'{iid}.json')


def fetch_one(cache, iid, force=False):
    p = cache_path(cache, iid)
    if os.path.exists(p) and not force: return 'cached'
    for attempt in range(4):
        try:
            req = urllib.request.Request(URL.format(iid), headers={'User-Agent': 'Mozilla/5.0 (item refresh script)'})
            body = urllib.request.urlopen(req, timeout=30).read()
            json.loads(body)                                   # only keep valid JSON
            if os.path.exists(p) and open(p, 'rb').read() != body:
                keep = load_tooltip(cache, iid, prev=True)      # keep the copy Wowhead replaced (removed levels),
                if not (keep and RLVL in keep['tooltip'] and RLVL not in open(p, encoding='utf-8').read()):
                    os.replace(p, cache_path(cache, iid, prev=True))   # but not over one that still had a level
            open(p, 'wb').write(body)
            return 'fetched'
        except urllib.error.HTTPError as e:
            if e.code == 404:
                open(p, 'w').write('{"missing":true}'); return 'missing'
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    return 'failed'


def fetch(ids, cache, force=False, workers=6):
    os.makedirs(cache, exist_ok=True)
    counts, t0 = {}, time.time()
    with cf.ThreadPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(lambda x: fetch_one(cache, x, force), ids)):
            counts[r] = counts.get(r, 0) + 1
            if (i + 1) % 1000 == 0: print(f'  {i + 1}/{len(ids)}  {time.time() - t0:.0f} s  {counts}', flush=True)
    print(f'{len(ids)} items: {counts}')


RLVL = '<!--rlvl-->'                              # the tooltip's required level marker


def load_tooltip(cache, iid, prev=False):
    p = cache_path(cache, iid, prev)
    if not os.path.exists(p): return None
    j = json.load(open(p, encoding='utf-8'))
    return None if j.get('missing') else j


def read(cache, iid, gone=()):
    """The parsed tooltip of one item, with req_gone: Wowhead shows no required level and it had one (in the copy
    this one replaced, or the item is named in gone). None if it isn't cached."""
    j = load_tooltip(cache, iid)
    if j is None: return None
    p = parse(j)
    old = load_tooltip(cache, iid, prev=True)
    p['req_gone'] = p['req'] is None and (iid in gone or (old is not None and RLVL in old['tooltip']))
    return p


# ---------- parsing a tooltip into our fields ----------

# statsText order (the order the original pipeline wrote; checked against every item on Nov 25, 2026)
TEXT_ORDER = ['DPS', 'Armor', 'Bonus Armor', 'Strength', 'Agility', 'Stamina', 'Intellect', 'Spirit',
              'Spell Power', 'Healing', 'Fire Spell Damage', 'Holy Spell Damage', 'Nature Spell Damage', 'Spell Damage',
              'Attack Power', 'Ranged Attack Power', 'Feral Attack Power', 'Frost Spell Damage', 'Defense',
              'Shadow Spell Damage', 'Block Value', 'Arcane Spell Damage', 'MP5', 'HP5', 'Spell Penetration',
              'Fire Resistance', 'Frost Resistance', 'Nature Resistance', 'Shadow Resistance', 'Arcane Resistance',
              'Holy Resistance', 'Melee Crit', 'Ranged Crit', 'Spell Crit', 'Crit', 'Melee Hit', 'Ranged Hit', 'Hit',
              'Block Chance', 'Dodge', 'Parry', 'Expertise', 'Haste']
# statsText label -> stats key; Forever has one Hit and one Crit, so the melee/ranged/spell ones count as those
KEY = {'Armor': 'armor', 'Bonus Armor': 'armor', 'Strength': 'strength', 'Agility': 'agility', 'Stamina': 'stamina',
       'Intellect': 'intellect', 'Spirit': 'spirit', 'Spell Power': 'spell_power', 'Healing': 'spell_healing',
       'Spell Damage': 'spell_damage', 'Fire Spell Damage': 'fire_damage', 'Frost Spell Damage': 'frost_damage',
       'Shadow Spell Damage': 'shadow_damage', 'Arcane Spell Damage': 'arcane_damage', 'Holy Spell Damage': 'holy_damage',
       'Nature Spell Damage': 'nature_damage', 'Attack Power': 'attack_power', 'Ranged Attack Power': 'ranged_attack_power',
       'Feral Attack Power': 'feral_attack_power', 'Defense': 'defense', 'Block Value': 'block', 'MP5': 'mp5',
       'HP5': 'hp5', 'Spell Penetration': 'spell_penetration', 'Fire Resistance': 'fire_resistance',
       'Frost Resistance': 'frost_resistance', 'Nature Resistance': 'nature_resistance',
       'Shadow Resistance': 'shadow_resistance', 'Arcane Resistance': 'arcane_resistance',
       'Holy Resistance': 'holy_resistance', 'Melee Hit': 'hit', 'Ranged Hit': 'hit', 'Hit': 'hit',
       'Melee Crit': 'crit', 'Ranged Crit': 'crit', 'Spell Crit': 'crit', 'Crit': 'crit', 'Block Chance': 'block_rating',
       'Dodge': 'dodge', 'Parry': 'parry', 'Expertise': 'expertise', 'Haste': 'haste'}
# Wowhead's item-list field name per label: the pipeline wrote the stats in this order
JKEY = {'Armor': 'armor', 'Bonus Armor': 'armorbonus', 'Strength': 'str', 'Agility': 'agi', 'Stamina': 'sta',
        'Intellect': 'int', 'Spirit': 'spi', 'Spell Power': 'splpwr', 'Healing': 'splheal', 'Spell Damage': 'spldmg',
        'Fire Spell Damage': 'firsplpwr', 'Frost Spell Damage': 'frosplpwr', 'Shadow Spell Damage': 'shasplpwr',
        'Arcane Spell Damage': 'arcsplpwr', 'Holy Spell Damage': 'holsplpwr', 'Nature Spell Damage': 'natsplpwr',
        'Attack Power': 'atkpwr', 'Ranged Attack Power': 'rgdatkpwr', 'Feral Attack Power': 'feratkpwr',
        'Defense': 'defrtng', 'Block Value': 'blockamount', 'MP5': 'manargn', 'HP5': 'healthrgn',
        'Spell Penetration': 'splpen', 'Fire Resistance': 'firres', 'Frost Resistance': 'frores',
        'Nature Resistance': 'natres', 'Shadow Resistance': 'shares', 'Arcane Resistance': 'arcres',
        'Holy Resistance': 'holres', 'Melee Hit': 'mlehitpct', 'Ranged Hit': 'rgdhitpct', 'Hit': 'hitrtng',
        'Melee Crit': 'mlecritstrkpct', 'Ranged Crit': 'rgdcritstrkpct', 'Spell Crit': 'splcritstrkpct',
        'Crit': 'critstrkrtng', 'Block Chance': 'blockrtng', 'Dodge': 'dodgertng', 'Parry': 'parryrtng',
        'Expertise': 'exprtng', 'Haste': 'hastertng'}
PCT = {'Melee Hit', 'Ranged Hit', 'Hit', 'Melee Crit', 'Ranged Crit', 'Spell Crit', 'Crit', 'Block Chance', 'Dodge',
       'Parry', 'Expertise', 'Haste'}
STAT_ID = {3: 'Agility', 4: 'Strength', 5: 'Intellect', 6: 'Spirit', 7: 'Stamina', 50: 'Bonus Armor'}
# "Equip:" lines (text after "Equip: ", HTML removed)
EQUIP = [
    (r'Increases damage and healing done by magical spells and effects by up to (\d+)\.', lambda m: [('Spell Power', m[1])]),
    (r'Increases healing done by up to (\d+) and damage done by up to (\d+) for all magical spells and effects\.',
     lambda m: [('Spell Power', m[2]), ('Healing', str(int(m[1]) - int(m[2])))]),
    (r'Increases healing done by (?:magical )?spells and effects by up to (\d+)\.', lambda m: [('Healing', m[1])]),
    (r'Increases damage done by (Fire|Frost|Shadow|Arcane|Holy|Nature) spells and effects by up to (\d+)\.',
     lambda m: [(m[1] + ' Spell Damage', m[2])]),
    (r'Increases damage done by magical spells and effects by up to (\d+)\.', lambda m: [('Spell Damage', m[1])]),
    (r'\+(\d+) Attack Power\.', lambda m: [('Attack Power', m[1])]),
    (r'\+(\d+) ranged Attack Power\.', lambda m: [('Ranged Attack Power', m[1])]),
    (r'\+(\d+) Attack Power in Cat, Bear, (?:and |)Dire Bear(?:, and Moonkin)? forms only\.', lambda m: [('Feral Attack Power', m[1])]),
    (r'Increased Defense \+(\d+)\.', lambda m: [('Defense', m[1])]),
    (r'Increases the block value of your shield by (\d+)\.', lambda m: [('Block Value', m[1])]),
    (r'Restores (\d+) mana per 5 sec\.', lambda m: [('MP5', m[1])]),
    (r'Restores (\d+) health per 5 sec\.', lambda m: [('HP5', m[1])]),
    (r'Decreases the magical resistances of your spell targets by (\d+)\.', lambda m: [('Spell Penetration', m[1])]),
    (r'Your spells pierce (\d+) Magical Resistance\.', lambda m: [('Spell Penetration', m[1])]),
    (r'Improves your chance to hit by ([\d.]+)%\.', lambda m: [('Hit', m[1])]),
    (r'Improves your chance to get a critical strike by ([\d.]+)%\.', lambda m: [('Crit', m[1])]),
    (r'Improves your chance to get a critical strike with spells by ([\d.]+)%\.', lambda m: [('Spell Crit', m[1])]),
    (r'Improves your chance to get a critical strike with melee and ranged attacks by ([\d.]+)%\.', lambda m: [('Crit', m[1])]),
    (r'Increases spell damage and healing by up to (\d+)\.(?: Grants an additional \d+ spell damage against \w+\.)?',
     lambda m: [('Spell Power', m[1])]),
    (r'Increases your chance to block attacks with a shield by ([\d.]+)%\.', lambda m: [('Block Chance', m[1])]),
    (r'Increases your chance to dodge an attack by ([\d.]+)%\.', lambda m: [('Dodge', m[1])]),
    (r'Increases your chance to parry an attack by ([\d.]+)%\.', lambda m: [('Parry', m[1])]),
    (r'Reduces chance to be dodged or parried by ([\d.]+)%\.', lambda m: [('Expertise', m[1])]),
    (r'Increases your attack (?:speed )?and casting speed by ([\d.]+)%\.', lambda m: [('Haste', m[1])]),
    (r'Improves your chance to hit with ranged weapons by ([\d.]+)%\.', lambda m: [('Ranged Hit', m[1])]),
]
EQUIP = [(re.compile(p, re.I), f) for p, f in EQUIP]


def _num(s):
    v = float(s); return int(v) if v == int(v) else v


def _fmt(v):
    return str(int(float(v))) if float(v) == int(float(v)) else ('%.2f' % float(v)).rstrip('0').rstrip('.')


def _round1(s):                                   # weapon DPS to 0.1 (the pipeline rounded Wowhead's value with round())
    return round(float(s), 1)


def strip(html):
    t = re.sub(r'<br\s*/?>', '\n', html)
    t = re.sub(r'<[^>]+>', '', t)
    return t.replace('&nbsp;', ' ')


def parse(j, slot=None):
    """Our fields from one tooltip: dict(name, ilvl, req, mask, quality, text, stats, speed, unknown=[lines not
    understood])."""
    t = j['tooltip']
    out = dict(name=j.get('name'), quality=j.get('quality'), unknown=[])
    out['mask'] = 0                               # no "Classes:" line: every class may use it
    m = re.search(r'Unique-Equipped: ([^<(]+?) \((\d+)\)', t)      # a unique-equipped group (plain "Unique" is not one)
    out['unique'] = m[1] if m and m[2] == '1' else None
    if m and m[2] != '1': out['unknown'].append(f'Unique-Equipped: {m[1]} ({m[2]})')
    m = re.search(r'Classes:(.*?)</div>', t)
    if m:
        for cls in re.findall(r'>([^<>]+)</a>', m[1]):
            if cls in CLASS_BIT: out['mask'] |= CLASS_BIT[cls]
            else: out['unknown'].append('Classes: ' + cls)
    m = re.search(r'<!--ilvl-->(\d+)', t); out['ilvl'] = int(m[1]) if m else None
    m = re.search(r'<!--rlvl-->(\d+)', t); out['req'] = int(m[1]) if m else None
    vals = []                                     # (label, value text)
    dps = speed = None
    m = re.search(r'<!--spd-->([\d.]+)', t)
    if m: speed = _num(m[1])
    m = re.search(r'\(([\d.]+) damage per second\)', t)
    if m: dps = _round1(m[1])
    m = re.search(r'<!--amr-->(\d+) Armor', t)
    if m: vals.append(('Armor', m[1]))
    for sid, v in re.findall(r'<!--stat(\d+)-->([+-]?\d+)', t):
        lab = STAT_ID.get(int(sid))
        if lab: vals.append((lab, v.lstrip('+')))
        else: out['unknown'].append(f'stat{sid} {v}')
    m = re.search(r'(?:<!--amr-->\d+ Armor</span>)?<br\s*/?>\s*(?:<span>)?(\d+) Block(?:</span>)?<', t)
    if m: vals.append(('Block Value', m[1]))
    rs = t.split('<!--rs-->', 1)[1].split('<!--e-->', 1)[0] if '<!--rs-->' in t else ''
    for v, school in re.findall(r'\+(\d+) (Fire|Frost|Nature|Shadow|Arcane|Holy) Resistance', rs):
        vals.append((school + ' Resistance', v))
    # green "+N ..." lines inside the stat block (rtg markers): attack power, mp5, hp5, spell power ...
    blk = t.split('<!--ebstats-->', 1)[1].split('<!--egstats-->', 1)[0] if '<!--ebstats-->' in t else ''
    for line in strip(blk).split('\n'):
        line = line.strip()
        if not line: continue
        hit = False
        for rx, f in EQUIP:
            mm = rx.fullmatch(line) or rx.fullmatch(line.rstrip('.') + '.')
            if mm: vals += f(mm); hit = True; break
        if not hit:
            mm = re.fullmatch(r'Restores \+?(\d+) (mana|health) per 5 sec\.', line)
            if mm: vals.append(('MP5' if mm[2] == 'mana' else 'HP5', mm[1])); continue
            mm = re.fullmatch(r'\+(\d+) (Ranged Attack Power|Attack Power|Defense|Block Value)', line)
            if mm: vals.append((mm[2], mm[1])); continue
            out['unknown'].append(line)
    body = strip(t)
    for line in re.findall(r'Equip: ([^\n]+)', body):
        line = line.strip()
        for rx, f in EQUIP:
            mm = rx.fullmatch(line)
            if mm: vals += f(mm); break
        else:
            out['unknown'].append('Equip: ' + line)
    # build statsText and stats as the pipeline did. It read Wowhead's item-list fields, which have no Shadow
    # Resistance and dropped negative stats: those are kept apart in 'gaps' so a refresh only shows real changes.
    out['gaps'] = [(lab, v) for lab, v in vals if lab == 'Shadow Resistance' or float(v) < 0]
    merged = {}                                   # the same stat twice (a shield's base block + an Equip line) adds up
    for lab, v in vals:
        if float(v) != 0 and (lab, v) not in out['gaps']:
            merged[lab] = _num(str(float(merged.get(lab, 0)) + float(v)))
    vals = [(lab, str(v)) for lab, v in merged.items()]
    vals.sort(key=lambda lv: TEXT_ORDER.index(lv[0]))
    parts = []
    if dps is not None:
        parts.append(f'DPS {_fmt(dps)} (speed {_fmt(speed)})')
    for lab, v in vals:
        parts.append(f'{lab} {_fmt(v)}{"%" if lab in PCT else ""}')
    stats = {}                                    # keys in the order of Wowhead's field names, as the pipeline wrote
    for lab, v in sorted(vals, key=lambda lv: JKEY[lv[0]]):
        k = KEY[lab]
        if k: stats[k] = stats.get(k, 0) + float(v)
    out['text'] = ', '.join(parts)
    out['stats'], out['speed'], out['dps'] = stats, speed, dps
    return out


def our_stats(stats, dps, ranged):
    """The stats dict in the pipeline's form: stats (floats), then the weapon DPS, then armor (an int)."""
    d = {k: float(v) for k, v in stats.items() if k != 'armor'}
    if dps is not None: d['ranged_dps' if ranged else 'weapon_dps'] = dps
    if 'armor' in stats: d['armor'] = int(stats['armor'])
    return d


# ---------- comparing with our data ----------

PCT_KEYS = {'hit', 'crit', 'dodge', 'parry', 'expertise', 'haste', 'block_rating'}
STATISH = re.compile(r'Attack Power|spells and effects|per 5 sec|health every|Spirit|Stamina|Strength|Agility|Intellect|'
                     r'critical|party members|chance to hit|Resistance|Spell Piercing|pierce|Defense|block|dodge|parry|Armor', re.I)


def canon(stats):
    """One form for stats that mean the same: Wowhead's older 'spell damage N + healing H' fields are spell power N
    plus H - N extra healing, as the newer items are stored."""
    s = dict(stats)
    if 'spell_damage' in s and 'spell_healing' in s and 'spell_power' not in s and s['spell_healing'] >= s['spell_damage']:
        sp = s.pop('spell_damage'); h = s.pop('spell_healing') - sp
        s['spell_power'] = sp
        if h: s['spell_healing'] = h
    return s


def same_meaning(a, b):
    a, b = canon(a), canon(b)
    if set(a) != set(b): return False
    for k in a:
        tol = 0.1001 if k.endswith('_dps') else 0.0501 if k in PCT_KEYS else 0
        if abs(a[k] - b[k]) > tol: return False
    return True


def is_ranged(r):
    return r[G.equip] in ('Ranged', 'Thrown') or r[G.type] == 'Wand'


def proposal(r, p):
    """Our item row r (data.json) as the tooltip p shows it now: {field index: new value}."""
    new = {G.ilvl: p['ilvl'], G.statsText: p['text'], G.quality: p['quality'],
           G.stats: our_stats(p['stats'], p['dps'], is_ranged(r)), G.speed: p['speed']}
    if p['name']: new[G.name] = p['name']
    new[G.mask] = p['mask']
    if not r[G.needs]:                                                      # profession items keep the level from their skill
        if p['req'] is not None: new[G.req] = p['req']
        elif p.get('req_gone') and not r[G.flags] & 1:                      # a hotfix removed it: estimate it
            new[G.req] = 60 if p['ilvl'] > 60 else max(1, p['ilvl'] - 5)
            new[G.flags] = r[G.flags] | 1
    return new


def classify(r, p):
    """'exact', 'same' (only the form differs), 'changed' (Wowhead shows something else), or 'review'."""
    new = proposal(r, p)
    cur = {i: (r[i] if i < len(r) else None) for i in new}
    if all(new[i] == cur[i] for i in new): return 'exact'
    others_same = all(new[i] == cur[i] for i in new if i not in (G.statsText, G.stats))
    if others_same and same_meaning(new[G.stats], r[G.stats]): return 'same'
    if any(STATISH.search(u) or u.startswith('Classes: ') for u in p['unknown']): return 'review'   # a class we don't know
    return 'changed'


def describe(r, p):
    new = proposal(r, p)
    names = {G.name: 'name', G.ilvl: 'item level', G.req: 'required level', G.mask: 'class mask', G.flags: 'flags',
             G.quality: 'quality', G.speed: 'speed'}
    out = []
    for i, n in names.items():
        old = r[i] if i < len(r) else None
        if i in new and new[i] != old: out.append(f'{n} {old} -> {new[i]}')
    if new[G.statsText] != r[G.statsText]: out.append(f'"{r[G.statsText]}" -> "{new[G.statsText]}"')
    return out


PAIRED = ('Finger', 'Trinket')                   # the slots worn twice: only their unique-equipped groups are kept


def unique_map(D):
    """data.json's unique-equipped groups as {item id: group}."""
    return {i: g for g, its in (D.get('unique') or {}).items() for i in its}


def compare(D, ids, cache, gone=()):
    rows = {}
    for r in D['items']: rows.setdefault(r[G.id], []).append(r)
    res = {'exact': [], 'same': [], 'changed': [], 'review': [], 'missing': [], 'unique': []}
    grp = unique_map(D)
    for iid in ids:
        p = read(cache, iid, gone)
        if p is None: res['missing'].append(iid); continue
        if iid in rows and rows[iid][0][G.equip] in PAIRED and p['unique'] != grp.get(iid):
            res['unique'].append(dict(id=iid, name=rows[iid][0][G.name], old=grp.get(iid), new=p['unique']))
        for r in rows.get(iid, []):
            c = classify(r, p)
            res[c].append(dict(id=iid, name=r[G.name], diff=describe(r, p), unknown=p['unknown']) if c in ('changed', 'review') else iid)
    return res


# ---------- applying ----------

def write_calc(rows, path, nl):
    open(path, 'w', encoding='utf-8', newline='').write(
        '[' + nl + (',' + nl).join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows) + nl + ']' + nl)


def set_unique(D, ids, cache):
    """Write the tooltips' unique-equipped groups of these items into D['unique'] ({group: [ids]}, both sorted).
    Returns how many items' groups changed."""
    grp, have, changed = unique_map(D), {r[G.id] for r in D['items'] if r[G.equip] in PAIRED}, 0
    for iid in ids:
        p = read(cache, iid)
        if p is None or iid not in have or p['unique'] == grp.get(iid): continue
        if p['unique']: grp[iid] = p['unique']
        else: del grp[iid]
        changed += 1
    out = {}
    for i, g in grp.items(): out.setdefault(g, []).append(i)
    if out or 'unique' in D: D['unique'] = {g: sorted(out[g]) for g in sorted(out)}
    return changed


def apply(D, ids, cache, force=False, gone=(), stamp=False, uniq_ids=None):
    """Write the changed rows among ids, and the unique-equipped groups of uniq_ids (default: ids)."""
    want = set(ids)
    res = compare(D, sorted(want), cache, gone)
    ok = {x['id'] for x in res['changed']} | ({x['id'] for x in res['review']} if force else set())
    skipped = sorted(want - ok)
    calc_raw = open(CALC, encoding='utf-8', newline='').read()
    nl = '\r\n' if '\r\n' in calc_raw else '\n'
    calc = json.loads(calc_raw)
    cmap = {c[C.id]: c for c in calc}
    done = 0
    for r in D['items']:
        if r[G.id] not in ok: continue
        p = read(cache, r[G.id], gone)
        for i, v in proposal(r, p).items():
            if i == G.speed:                             # the last field, on weapons only
                del r[G.speed:]
                if v is not None: r.append(v)
            else:
                r[i] = v
        c = cmap.get(r[G.id])
        if c:
            copy_to_calc(r, c)
            c[C.name], c[C.mask], c[C.flags] = r[G.name], r[G.mask], r[G.flags]
        done += 1
    nu = set_unique(D, sorted(want if uniq_ids is None else set(uniq_ids)), cache)
    import datetime
    if stamp:                                            # every item was compared: the whole list is checked today
        D['pulled'] = f"{D['pulled'].split(';')[0]}; item stats checked against Wowhead {datetime.date.today().isoformat()}"
    gear_raw = open(GEAR, encoding='utf-8', newline='').read()
    open(GEAR, 'w', encoding='utf-8', newline='').write(json.dumps(D, ensure_ascii=True, separators=(',', ':')) +
                                                          ('\n' if gear_raw.endswith('\n') else ''))
    write_calc(calc, CALC, nl)
    print(f'updated {done} item rows ({len(ok)} items) in site/gear/data.json and site/calc/items.json, '
          f'and the unique-equipped group of {nu} items')
    if skipped: print(f'not changed (exact, same meaning, review without --force, or not found): {skipped[:30]}'
                      f'{" ..." if len(skipped) > 30 else ""}')


# ---------- command line ----------

def main(argv):
    if not argv or argv[0] not in ('fetch', 'compare', 'apply'): sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    opt = lambda name, default=None: args[args.index(name) + 1] if name in args else default
    cache = os.path.abspath(opt('--cache', os.path.join(HERE, '.cache', 'wowhead-tooltips')))
    D = json.load(open(GEAR, encoding='utf-8'))
    all_ids = sorted({r[G.id] for r in D['items']})
    ids = [int(x) for x in opt('--ids').split(',')] if opt('--ids') else all_ids
    if cmd == 'fetch':
        return fetch(ids, cache, force='--force' in args)
    gone = {int(x) for x in opt('--req-gone').split(',')} if opt('--req-gone') else set()
    if cmd == 'compare':
        res = compare(D, ids, cache, gone)
        print(f"{len(ids)} items: {len(res['exact'])} rows exact, {len(res['same'])} the same in another form, "
              f"{len(res['changed'])} changed on Wowhead, {len(res['review'])} to read by hand, "
              f"{len(res['missing'])} not in the cache")
        print(f"{len(res['unique'])} items whose unique-equipped group differs (apply writes them)")
        for x in res['unique']: print(f"  {x['id']} {x['name']}: {x['old']} -> {x['new']}")
        for k in ('changed', 'review'):
            print(f'\n{k}:')
            for x in res[k]:
                print(f"  {x['id']} {x['name']}: " + '; '.join(x['diff']))
                if k == 'review': print('      not understood: ' + ' | '.join(u for u in x['unknown']
                                                                   if STATISH.search(u) or u.startswith('Classes: ')))
        if opt('--out'): json.dump(res, open(opt('--out'), 'w', encoding='utf-8'), indent=1)
        return
    if cmd == 'apply':
        uniq_ids = None                                    # --ids: those items' groups; --all: every item's
        if '--all' in args: ids, uniq_ids = [x['id'] for x in compare(D, all_ids, cache, gone)['changed']], all_ids
        elif not opt('--ids'): sys.exit('apply needs --ids or --all')
        return apply(D, ids, cache, force='--force' in args, gone=gone, stamp='--all' in args, uniq_ids=uniq_ids)


if __name__ == '__main__':
    main(sys.argv[1:])
