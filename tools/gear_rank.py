"""The Gear Finder's ranking in Python: a line-for-line copy of site/gear/rank.js (GearRank.rankRows).

rank.js is the source of truth: the Gear Finder page and the in-game addon (tools/gen_addon_data.mjs) both use it.
This module is the only Python copy. The stat-weight simulation (site/gear/stat_weights_sim.txt, Hunter re-pick loop)
and the weapon-pick search (tools/gear_weapons.py) use it. tools/gear_rank_check.py checks that it ranks exactly like
rank.js for every spec, level, faction and source setting: run it after changing either file.

Items are data.json rows:
[name, slot, type, ilvl, reqLevel, source, statsText, quality, faction, classMask, itemID, stats, profession, flags, needs]
"""
import json
import math

CLASS_BIT = dict(Warrior=1, Paladin=2, Hunter=4, Rogue=8, Priest=16, Shaman=32, Mage=64, Warlock=128, Druid=256)
# ---- what each class can use (Classic proficiencies) ----
MELEE = {
    'Warrior': {'oneHand': ['Axe', 'Mace', 'Sword', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Axe', 'Mace', 'Sword', 'Polearm', 'Staff']},
    'Paladin': {'oneHand': ['Axe', 'Mace', 'Sword', 'Miscellaneous'], 'twoHand': ['Axe', 'Mace', 'Sword', 'Polearm']},
    'Hunter': {'oneHand': ['Axe', 'Sword', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Axe', 'Sword', 'Polearm', 'Staff']},
    'Rogue': {'oneHand': ['Sword', 'Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': []},
    'Priest': {'oneHand': ['Mace', 'Dagger', 'Miscellaneous'], 'twoHand': ['Staff']},
    'Shaman': {'oneHand': ['Axe', 'Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Axe', 'Mace', 'Staff']},
    'Mage': {'oneHand': ['Sword', 'Dagger', 'Miscellaneous'], 'twoHand': ['Staff']},
    'Warlock': {'oneHand': ['Sword', 'Dagger', 'Miscellaneous'], 'twoHand': ['Staff']},
    'Druid': {'oneHand': ['Mace', 'Dagger', 'Fist Weapon', 'Miscellaneous'], 'twoHand': ['Mace', 'Staff']},
}
RANGED_OK = {'Warrior': ['Bow', 'Gun', 'Crossbow', 'Thrown'], 'Hunter': ['Bow', 'Gun', 'Crossbow', 'Thrown'],
             'Rogue': ['Bow', 'Gun', 'Crossbow', 'Thrown'], 'Priest': ['Wand'], 'Mage': ['Wand'], 'Warlock': ['Wand']}
RELIC = {'Paladin': 'Libram', 'Shaman': 'Totem', 'Druid': 'Idol'}
SHIELD = {'Warrior', 'Paladin', 'Shaman'}
DUAL = {'Warrior', 'Rogue', 'Hunter'}
# specs that fight with two one-handers: their #1 and #2 weapons are worn together and the Off Hand row is not used
DUAL_SPECS = {'fury-warrior', 'combat-rogue', 'assassination-rogue', 'subtlety-rogue'}
# specs built around a two-handed weapon: never an off-hand
TWOHAND_SPECS = {'arms-warrior', 'retribution-paladin', 'enhancement-shaman', 'feral-dps-druid', 'feral-tank-druid'}
# Hunters: their melee weapon is mostly a stat stick, so compare a two-hander with a pair of one-handers
PAIR_OR_2H = {'Hunter'}
ARMOR_ROWS = ['Head', 'Shoulder', 'Chest', 'Wrist', 'Hands', 'Waist', 'Legs', 'Feet']
ROWS = ['Head', 'Neck', 'Shoulder', 'Back', 'Chest', 'Wrist', 'Hands', 'Waist', 'Legs', 'Feet', 'Rings', 'Trinkets',
        'Weapon', 'Off Hand', 'Ranged']
ONE = ('One-Hand', 'Main Hand', 'Off Hand (Weapon)')


def armor_ok(cls, typ, L):
    if not typ or typ in ('Cloth', 'Miscellaneous'): return True
    if typ == 'Leather': return cls not in ('Priest', 'Mage', 'Warlock')
    if typ == 'Mail': return cls in ('Warrior', 'Paladin') or (cls in ('Hunter', 'Shaman') and L >= 40)
    if typ == 'Plate': return cls in ('Warrior', 'Paladin') and L >= 40
    return True


def armor_tiers(cls, L):
    """Best armor type first; a slot falls back to the next type only if it has nothing of the better one."""
    if cls in ('Warrior', 'Paladin'): return ['Plate', 'Mail', 'Leather', 'Cloth'] if L >= 40 else ['Mail', 'Leather', 'Cloth']
    if cls in ('Hunter', 'Shaman'): return ['Mail', 'Leather', 'Cloth'] if L >= 40 else ['Leather', 'Cloth']
    if cls in ('Rogue', 'Druid'): return ['Leather', 'Cloth']
    return ['Cloth']


def rows_for(it, S, L):
    """Which finder row an item can fill."""
    slot, typ, cls = it[1], it[2], S['cls']
    tank_no_2h = S['role'] == 'tank' and cls != 'Druid'
    if slot in ARMOR_ROWS: return [slot] if armor_ok(cls, typ, L) else []
    if slot in ('Neck', 'Back'): return [slot]
    if slot == 'Finger': return ['Rings']
    if slot == 'Trinket': return ['Trinkets']
    if slot == 'Main Hand': return ['Weapon'] if typ in MELEE[cls]['oneHand'] else []
    if slot == 'One-Hand':
        if typ not in MELEE[cls]['oneHand']: return []
        return ['Weapon', 'Off Hand'] if cls in DUAL else ['Weapon']
    if slot == 'Two-Hand': return ['Weapon'] if (not tank_no_2h and typ in MELEE[cls]['twoHand']) else []
    if slot == 'Off Hand (Weapon)': return ['Off Hand'] if cls in DUAL and typ in MELEE[cls]['oneHand'] else []
    if slot == 'Off Hand (Shield)': return ['Off Hand'] if cls in SHIELD else []
    if slot == 'Held In Off-hand': return ['Off Hand']
    if slot in ('Ranged', 'Thrown'): return ['Ranged'] if typ in RANGED_OK.get(cls, []) else []
    if slot == 'Relic': return ['Ranged'] if RELIC.get(cls) == typ else []
    return []


def js_round2(x):
    """JavaScript's Math.round(x * 100) / 100 (halves round up, unlike Python's round)."""
    return math.floor(x * 100 + 0.5) / 100


def weights_at(S, L):
    """The spec's weights at level L: linear between the simulated levels, rounded to 2 decimals (as rank.js does)."""
    ks = sorted(int(k) for k in S['wl'])
    if L <= ks[0]: return S['wl'][str(ks[0])]
    if L >= ks[-1]: return S['wl'][str(ks[-1])]
    a, b = ks[0], ks[1]
    for j in range(len(ks) - 1):
        if ks[j] <= L <= ks[j + 1]: a, b = ks[j], ks[j + 1]; break
    t = (L - a) / (b - a); wa, wb = S['wl'][str(a)], S['wl'][str(b)]
    out = {}
    for k in list(wa) + [k for k in wb if k not in wa]:
        out[k] = js_round2((wa.get(k) or 0) + t * ((wb.get(k) or 0) - (wa.get(k) or 0)))
    return out


def score(it, W):
    s = 0
    for k, v in it[11].items():
        if W.get(k): s += v * W[k]
    return s


def speed_of(it):
    """Weapon speed (item field 15, weapons only), as rank.js's speedOf."""
    return float(it[15]) if len(it) > 15 else None


def sig_of(it):
    """Item signature [slot, type, speed, sorted stats]: Alliance/Horde twins and copies match (as rank.js's sigOf)."""
    return (it[1], it[2], speed_of(it), tuple(sorted(it[11].items())))


def _by_score(pool):
    return sorted(pool, key=lambda x: (-x[0], -x[1][3]))


def _pick2(pool):
    """Best valid main hand + off hand pair from one-handers, then the next best."""
    seen, cand = set(), []
    for x in _by_score(pool):
        sl = x[1][1]
        if sl not in ONE: continue
        if x[1][0] in seen: continue
        seen.add(x[1][0]); cand.append(x)
    mh_ok = lambda sl: sl != 'Off Hand (Weapon)'
    oh_ok = lambda sl: sl != 'Main Hand'
    best = None; lim = min(len(cand), 40)
    for i in range(lim):
        for j in range(i + 1, lim):
            a, b = cand[i][1][1], cand[j][1][1]
            if not ((mh_ok(a) and oh_ok(b)) or (mh_ok(b) and oh_ok(a))): continue
            v = cand[i][0] + cand[j][0]
            if best is None or v > best[0]: best = (v, i, j)
    if best is None: return dict(order=cand, score=cand[0][0] if cand else -math.inf)
    o = [cand[best[1]], cand[best[2]]]
    if not mh_ok(o[0][1][1]) or not oh_ok(o[1][1][1]): o.reverse()
    return dict(order=o + [x for k, x in enumerate(cand) if k not in (best[1], best[2])], score=best[0])


def rank_rows(D, key, L, fac=0, incl_no_src=False, use_wsim=True):
    """Rank every usable item for one spec at one level, exactly as rank.js's rankRows.

    Returns dict(S, W, tiers, usedType, usable, ohMode, weaponNotes, rows): rows maps each finder row to its ordered
    [score, item] pairs. use_wsim=False skips the simulated weapon picks (the ranking by score alone)."""
    S = D['specs'][key]
    W = weights_at(S, L); bit = CLASS_BIT[S['cls']]
    pools = {r: [] for r in ROWS}
    usable = 0
    for it in D['items']:
        if it[4] > L: continue
        if it[9] and not (it[9] & bit): continue
        if fac and it[8] and it[8] != fac: continue
        if (it[13] & 2) and not incl_no_src: continue
        rs = rows_for(it, S, L)
        if not rs: continue
        usable += 1; sc = score(it, W)
        for r in rs: pools[r].append([sc, it])
    tiers = armor_tiers(S['cls'], L); used_type = {}
    for r in ROWS:
        if r not in ARMOR_ROWS: continue
        t = next((t for t in tiers if any(x[1][2] == t for x in pools[r])), None)
        if t: pools[r] = [x for x in pools[r] if x[1][2] == t]; used_type[r] = t
    # ---- weapons: two-hander alone, or a one-hander plus an off-hand, or two one-handers (dual-wield specs) ----
    orig_w, orig_o = list(pools['Weapon']), list(pools['Off Hand'])
    top2h_all = _by_score([x for x in pools['Weapon'] if x[1][1] == 'Two-Hand'])
    is_dual = key in DUAL_SPECS
    if S['cls'] in PAIR_OR_2H:
        pr = _pick2(pools['Weapon'] + pools['Off Hand'])
        is_dual = not (top2h_all and top2h_all[0][0] >= pr['score'])
    if key in TWOHAND_SPECS and top2h_all:
        pools['Weapon'] = top2h_all; pools['Off Hand'] = []
    oh_mode, notes = 'normal', []
    if is_dual:
        pools['Weapon'] = _pick2(pools['Weapon'] + pools['Off Hand'])['order']; pools['Off Hand'] = []; oh_mode = 'dual'
        notes = ['Dual wield: #1 main hand, #2 off hand.']
    elif key in TWOHAND_SPECS and top2h_all:
        oh_mode = 'twohand'
        notes = ['Two-handed spec: no off-hand.']
    else:
        top2h = _by_score([x for x in pools['Weapon'] if x[1][1] == 'Two-Hand'])
        top1h = _by_score([x for x in pools['Weapon'] if x[1][1] != 'Two-Hand'])
        ohs = _by_score(pools['Off Hand'])
        if top1h:
            oh = next((x for x in ohs if x[1][0] != top1h[0][1][0]), None)
            one_hand_best = top1h[0][0] + (oh[0] if oh else 0)
        else:
            one_hand_best = -math.inf
        if top2h and top2h[0][0] > one_hand_best:
            pools['Weapon'] = top2h; pools['Off Hand'] = []; oh_mode = 'twohand'
            notes = ['Two-handed: scores higher than your best one-hander plus off-hand.']
        elif top1h:
            pools['Weapon'] = top1h
            if top2h: notes = ['One-handed: your best one-hander plus off-hand scores higher than any two-hander.']
    # ---- weapons picked by damage simulation (precomputed for every level; stat weights can't see weapon speed or type) ----
    sims = ((D.get('wsim') or {}).get(key) or {}).get(str(L)) or [] if use_wsim else []
    if sims:
        sim_note = '#1 chosen by damage simulation (weapon speed and type count), the rest by score.'
        for im, io in sims:
            sm = sig_of(D['items'][im]); so = sig_of(D['items'][io]) if io is not None else None
            xm = next((x for x in orig_w if sig_of(x[1]) == sm), None)
            xo = next((x for x in orig_o + orig_w if sig_of(x[1]) == so and (not xm or x[1][0] != xm[1][0])), None) if so else None
            if not xm or (so and not xo): continue                 # not available with the current filters: try the next best
            if xm[1][1] == 'Two-Hand':
                pools['Weapon'] = [xm] + _by_score([x for x in orig_w if x[1][1] == 'Two-Hand' and x is not xm])
                pools['Off Hand'] = []; oh_mode = 'twohand'
                notes = ['Two-handed spec: no off-hand.' if key in TWOHAND_SPECS else 'Two-handed: simulates higher than your best pair of one-handers.', sim_note]
            elif xo and xo[1][1] in ONE and (key in DUAL_SPECS or S['cls'] in PAIR_OR_2H):
                rest = _by_score([x for x in orig_w + orig_o if x[1][1] in ONE and x[1][0] != xm[1][0] and x[1][0] != xo[1][0]])
                seen, uniq = set(), []
                for x in rest:
                    if x[1][0] in seen: continue
                    seen.add(x[1][0]); uniq.append(x)
                pools['Weapon'] = [xm, xo] + uniq; pools['Off Hand'] = []; oh_mode = 'dual'
                notes = ['Dual wield: #1 main hand, #2 off hand, both chosen by damage simulation (weapon speed and type count).']
            else:
                pools['Weapon'] = [xm] + _by_score([x for x in orig_w if x[1][1] != 'Two-Hand' and x is not xm])
                if oh_mode != 'normal': pools['Off Hand'] = orig_o; oh_mode = 'normal'
                notes = [sim_note]
            break
    ordered = {}
    for r in ROWS:
        keep = r == 'Weapon' and (oh_mode == 'dual' or bool(sims))
        ordered[r] = pools[r] if keep else _by_score(pools[r])
    return dict(S=S, W=W, tiers=tiers, usedType=used_type, usable=usable, ohMode=oh_mode, weaponNotes=notes, rows=ordered)


def bis(D, key, L, force=None, want_candidates=False):
    """The character the Gear Finder dresses by score (no faction filter, no items without a source, no simulated
    weapons): #1 in every row (#1 and #2 for rings and trinkets), its weapon setup, and the summed stats.

    Used by the Hunter re-pick loop and the weapon-pick search. want_candidates returns the top-scoring weapons
    instead; force=(main hand, off hand or None) swaps in other weapons."""
    R = rank_rows(D, key, L, 0, False, use_wsim=False)
    rows, mode = R['rows'], R['ohMode']

    def top(r, n):
        got, names = [], set()
        for _, it in rows[r]:
            if it[0] in names: continue
            names.add(it[0]); got.append(it)
            if len(got) == n: break
        return got
    gear = {r: top(r, 2 if r in ('Rings', 'Trinkets') else 1) for r in ROWS}
    if mode == 'dual':
        gear['Weapon'], gear['Off Hand'] = [rows['Weapon'][0][1]], [rows['Weapon'][1][1]]
    elif mode == 'twohand':
        gear['Weapon'], gear['Off Hand'] = [rows['Weapon'][0][1]], []
    else:
        w = rows['Weapon'][0][1]
        oh = next((x for x in rows['Off Hand'] if x[1][0] != w[0]), None)
        gear['Weapon'], gear['Off Hand'] = [w], ([oh[1]] if oh else [])
    if want_candidates:                                   # top weapons by score, for the weapon search
        P = rank_rows_pools(D, key, L)

        def uniq(lst, n):
            out, seen = [], set()
            for x in lst:
                it = x[1]; s = (speed_of(it), it[2], tuple(sorted(it[11].items())))     # Alliance/Horde twins count once
                if s in seen: continue
                seen.add(s); out.append(it)
                if len(out) == n: break
            return out
        one = [x for x in _by_score(P['Weapon'] + P['Off Hand']) if x[1][1] in ONE]
        return dict(mh=uniq([x for x in one if x[1][1] != 'Off Hand (Weapon)'], 10),
                    oh=uniq([x for x in _by_score(P['Off Hand']) if x[1][1] != 'Main Hand'], 10),
                    two=uniq(_by_score([x for x in P['Weapon'] if x[1][1] == 'Two-Hand']), 8),
                    cur=(gear['Weapon'][0], gear['Off Hand'][0] if gear['Off Hand'] else None))
    if force is not None:
        gear['Weapon'], gear['Off Hand'] = [force[0]], ([force[1]] if force[1] else [])
    w = gear['Weapon'][0]
    stats = {}
    for r, its in gear.items():
        for it in its:
            for k, v in it[11].items():
                if k == 'weapon_dps' and r == 'Off Hand': continue
                stats[k] = stats.get(k, 0) + v
    mh = dict(dps=w[11].get('weapon_dps', 0), speed=speed_of(w) or 2.6, twohand=w[1] == 'Two-Hand', type=w[2])
    ohw = {}
    if gear['Off Hand'] and gear['Off Hand'][0][1] in ('One-Hand', 'Off Hand (Weapon)'):
        o = gear['Off Hand'][0]; ohw = dict(dps=o[11].get('weapon_dps', 0), speed=speed_of(o) or 2.6)
    r = gear['Ranged'][0] if gear['Ranged'] else None
    rng = dict(dps=r[11].get('ranged_dps', 0), speed=speed_of(r) or 2.8) if r and r[2] != 'Wand' else {}
    wand = dict(dps=r[11].get('ranged_dps', r[11].get('weapon_dps', 0)), speed=speed_of(r) or 1.5) if r and r[2] == 'Wand' else {}
    names = {rr: [i[0] for i in its] for rr, its in gear.items()}
    return dict(stats=stats, mh=mh, oh=ohw, ranged=rng, wand=wand, items=names,
                shield=bool(gear['Off Hand'] and gear['Off Hand'][0][1] == 'Off Hand (Shield)'))


def rank_rows_pools(D, key, L, fac=0, incl_no_src=False):
    """The Weapon and Off Hand pools before any weapon rule: every usable weapon with its score."""
    S = D['specs'][key]; W = weights_at(S, L); bit = CLASS_BIT[S['cls']]
    pools = {'Weapon': [], 'Off Hand': []}
    for it in D['items']:
        if it[4] > L or (it[9] and not (it[9] & bit)) or (fac and it[8] and it[8] != fac) or ((it[13] & 2) and not incl_no_src): continue
        rs = [r for r in rows_for(it, S, L) if r in pools]
        if not rs: continue
        sc = score(it, W)
        for r in rs: pools[r].append([sc, it])
    return pools


def load(path):
    return json.load(open(path, encoding='utf-8'))
