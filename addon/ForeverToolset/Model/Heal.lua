-- Forever Toolset model: port of site/calc/py/heal.py (healer HPS and time until out of mana).
-- All five healing specs: Holy Paladin, Holy and Discipline Priest, Restoration Shaman, Restoration Druid.
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff, psum = Py.truthy, Py.b, Py.iff, Py.sum
local max, min = math.max, math.min

local H = {}
ns.Heal = H

H.FIGHT = 120.0
H.PARTY = 1
H.BASE_MANA = M.BASE_MANA     -- the model's tables (tables.json "model")
H.REGEN = M.REGEN
H.SPELL_CRIT = M.SPELL_CRIT

local function Ra(name, talent) return M.R(name, nil, nil, talent or false) end
local function Rc(name)
  local c = M.R(name, "cost")
  if c > 0 then return c end
  return 1.0
end
H.Ra, H.Rc = Ra, Rc

-- uses per second of a cooldown in a 2-minute window, used at the start
function H.cap_cd(cd)
  if cd < H.FIGHT then return 1 / cd end
  return 1 / H.FIGHT
end

-- The healers' stats step: char() with the self-buffs (buffs, nil = true: a Druid's Mark of the Wild; a Paladin's
-- Blessing of Kings once learned at 20, the tank's constant and gate, else Blessing of Wisdom, never both), the intellect
-- and spirit talents (after the buffs), spell crit, healing power H (Spiritual Guidance), mana, regeneration and haste
function H.stats(key, buffs)
  if buffs == nil then buffs = true end
  local s = M.char(key)
  local T = M.Tget(s.tal)
  local cls = s.cls
  local kings = 1.0
  if buffs and cls == "Druid" then M.mark_of_the_wild(s) end                -- Mark of the Wild on itself
  if buffs and cls == "Paladin" then
    local T6 = ns.Tank60
    T6.MODE = M.MODE
    T6.apply_level(M.LV, M.R, M.lin, M.paladin_consts())
    kings = T6.KINGS                                                         -- the tank's Kings: 1.10 once learned (20), else 1.0
    for _, k in ipairs({ "strength", "agility", "stamina", "intellect", "spirit" }) do s[k] = s[k] * kings end
  end
  M.talent_stat_mults(s, T)
  M.CLS[1] = cls:lower()
  if buffs and cls == "Paladin" and kings == 1.0 then s.mp5 = s.mp5 + 40 * M.R("Blessing of Wisdom", nil, "paladin") end
  local b, per = H.SPELL_CRIT[cls][1], H.SPELL_CRIT[cls][2]
  s.scrit = (b + s.intellect / (per * max(0.2, M.LV / 60)) + s.crit + iff(T("Conviction") == 3, 6, 2 * T("Conviction", 0))
    + 5 * (T("Thundering Strikes", 0) / 5) + 2 * T("Nature's Majesty", 0)) / 100
  s.H = s.spell_healing + s.spell_power + 0.05 * T("Spiritual Guidance", 0) * s.spirit
  s.mana = H.BASE_MANA[cls] * M.lin() + 15 * s.intellect
  local rb, div = H.REGEN[cls][1], H.REGEN[cls][2]
  s.spirit_regen = (rb + s.spirit / div) / 2
  local cr
  if cls == "Paladin" then cr = 0.15 * T("Reverence", 0)
  elseif cls == "Priest" then cr = T("Meditation", 0) / 6
  elseif cls == "Shaman" then cr = T("Mindfulness", 0) / 6
  else cr = T("Reflection", 0) / 6 end
  s.cast_regen = cr
  s.haste_m = 1 + s.haste / 100
  return s
end

-- kw: cap, targets, crit, cm, hot, mana_back, gcd, extra, lo (Python keyword arguments)
function H.spell(name, heal, ct, cost, kw)
  kw = kw or {}
  local function d(k, v) if kw[k] == nil then return v end return kw[k] end
  return { name = name, heal = heal, ct = ct, cost = cost, cap = d("cap", false), targets = d("targets", 1), crit = kw.crit,
    cm = d("cm", 1.5), hot = d("hot", false), mana_back = d("mana_back", 0.0), gcd = d("gcd", 1.5), extra = kw.extra or {},
    lo = d("lo", 0.0) }
end

-- expected healing and mana per cast, after crits and mana returns
function H.finish(s, sp)
  for _, x in ipairs(sp) do
    local c = min(1.0, x.crit)
    x.per = x.heal * x.targets * (1 + c * (x.cm - 1)) + Py.get(x.extra, "absorb_on_crit", 0) * c
    x.mana = x.cost - x.mana_back * c - Py.get(x.extra, "flat_back", 0)
    x.time = iff(x.ct > 0, x.ct / s.haste_m, 0.0)
    x.time = max(x.time, max(1.0, x.gcd / s.haste_m))
  end
  return sp
end

-- oath = true: Oath of Light (talent) sits on the tank for the whole fight (it lasts an hour), so Holy Light, Flash of
-- Light and Holy Shock get its flat bonus and Boundless Light gives nothing.
-- infusion = true: Holy Shock is cast on cooldown, and its crits keep Infusion of Light (talent) up for part of the fight.
-- SPECS tries every combination and keeps the best.
function H.paladin(s, oath, infusion)
  local T = M.Tget(s.tal); local Hp = s.H; local c = s.scrit
  local spell = H.spell
  local hl_m = 1 + 0.04 * T("Healing Light", 0)
  local cm = 1 + 0.5 * (1 + 0.1 * T("Holy Power", 0))
  local illum = 0.14 * T("Illumination", 0)                                  -- 70% at 5/5 (Blizzard, Dec 15; was 50%)
  oath = (oath or false) and truthy(T("Oath of Light"))
  -- Oath of Light bonuses at 60 (notes over Wowhead, whose tooltip shows 0): Holy Shock 600 and Flash of Light 350 from
  -- Blizzard's Dec 15 hotfix (were 345 and 175); Holy Light 600 from the game files (wowsims/forever), which also give
  -- each bonus as a fixed amount per level, so lin(). It costs no mana (Dec 15).
  local o_hl, o_fl, o_hs = 0, 0, 0
  if oath then o_hl, o_fl, o_hs = 600 * M.lin(), 350 * M.lin(), 600 * M.lin() end
  local hs_on = b2n(T("Holy Shock"))
  local hs_heal = (768 * Ra("Holy Shock (heal)", true) + 0.429 * Hp + o_hs) * hl_m * hs_on   -- heal ranks 274/374/552/768: Wowhead Forever's 137/187/276/384 doubled (Blizzard, Dec 15)
  local hs_cost = 325 * Rc("Holy Shock") * (1 - 0.02 * T("Benediction", 0))
  local lv = (720 * Ra("Light's Vigil", true) + 0.143 * Hp) * b2n(T("Light's Vigil")) * hs_on
  local bl = iff(oath, 0, 0.15 * T("Boundless Light", 0))                  -- Holy Shock crit on allies without the Oath
  -- Infusion of Light (Blizzard, Dec 15: no charges): a Holy Shock crit makes every Holy Light cast 0.5 s a rank faster for
  -- 15 s. With a Holy Shock every 10 s it is up unless the last 1.5 casts all failed to crit. Flash of Light crits are left out.
  infusion = (infusion or false) and hs_on == 1 and truthy(T("Infusion of Light"))
  local inf_up = 0.0
  if infusion then inf_up = 1 - (1 - min(1.0, c + bl)) ^ 1.5 end
  -- Holy Light's average cast time: that share of the time goes to fast casts, the rest to 2.5 s ones, so average the casts per second
  local hl_ct = 1 / (inf_up / (2.5 - 0.5 * T("Infusion of Light", 0)) + (1 - inf_up) / 2.5)
  local lv_cost = 1072 * Rc("Light's Vigil")                                -- mana 584/800/1072: Wowhead Forever's 730/1000/1340 less 20% (Blizzard, Dec 15)
  local sp = {
    spell("Holy Light", (1609 * Ra("Holy Light") + 0.714 * Hp + o_hl) * hl_m, hl_ct, 660 * Rc("Holy Light"),
      { crit = c, cm = cm, mana_back = illum * 660 * Rc("Holy Light") }),
    spell("Flash of Light", (316 * Ra("Flash of Light") + 0.429 * Hp + o_fl) * hl_m * b2n(Ra("Flash of Light") > 0), 1.5, 140 * Rc("Flash of Light"),
      { crit = c, cm = cm, mana_back = illum * 140 * Rc("Flash of Light") }),
    spell("Holy Shock", hs_heal, 0, hs_cost, { cap = 1 / 10, crit = c + bl, cm = cm, mana_back = illum * 325 * Rc("Holy Shock"),
      lo = iff(infusion, 1 / 10, 0.0) }),
    spell("Light's Vigil + Holy Shock", 0, 1.5 + 1.5, lv_cost + hs_cost, { cap = 1 / 6, crit = c + bl, cm = cm,
      mana_back = illum * (lv_cost + 325 * Rc("Holy Shock")), extra = {} }),
    spell("Divine Favor (crit Holy Light)", (1609 * Ra("Holy Light") + 0.714 * Hp + o_hl) * hl_m * b2n(T("Divine Favor")), hl_ct,
      660 * Rc("Holy Light") + 0.04 * H.BASE_MANA.Paladin * M.lin(), { cap = H.cap_cd(120), crit = 1.0, cm = cm, mana_back = illum * 660 * Rc("Holy Light") }),
  }
  local vig = sp[4]; vig.heal = (hs_heal + H.PARTY * lv) * b2n(T("Light's Vigil"))
  return H.finish(s, sp), {}
end

-- most healing per second within cast time and cooldowns (linear program)
function H.best_rotation(s, sp, info)
  local c, row, bnd = {}, {}, {}
  for i, x in ipairs(sp) do c[i] = -x.per; row[i] = x.time; bnd[i] = { x.lo, x.cap } end
  local res = ns.linprog(c, { row }, { 1.0 }, bnd)
  local r = Py.od()
  for i, x in ipairs(sp) do Py.set(r, x.name, res.x[i]) end
  local hps = -res.fun
  local br = Py.od()
  for _, x in ipairs(sp) do if r[x.name] > 1e-9 then Py.set(br, x.name, r[x.name] * x.per) end end
  local parts = {}
  for i, x in ipairs(sp) do parts[i] = r[x.name] * x.mana end
  local mps = psum(parts)
  if truthy(info.litany) then
    local cnt, tot_l, cnt_max = {}, {}, nil
    for _, x in ipairs(sp) do
      if x.cost > 0 then
        cnt[x.name] = r[x.name]; tot_l[#tot_l + 1] = r[x.name]
        if cnt_max == nil or r[x.name] > cnt_max then cnt_max = r[x.name] end
      end
    end
    local tot = psum(tot_l)
    if tot > 0 then
      local switches = min(tot, 2 * (tot - cnt_max))
      local ac = {}
      for _, x in ipairs(sp) do if x.cost > 0 then ac[#ac + 1] = cnt[x.name] * x.cost end end
      local avg_cost = psum(ac) / tot
      mps = mps - info.litany * avg_cost * switches
    end
  end
  if truthy(info.passive_hps) then
    local nm, v = info.passive_hps[1], info.passive_hps[2]
    Py.set(br, nm, v); hps = hps + v; mps = mps + Py.get(info, "passive_mps", 0)
  end
  return hps, br, mps, r
end

-- seconds from full mana until empty while casting the max-HPS rotation (up to 30 minutes); nil if it never runs out
function H.oom(s, key, mps, r, sp)
  local T = M.Tget(s.tal); local cls = s.cls
  local regen = s.mp5 / 5 + s.cast_regen * s.spirit_regen
  local mana = s.mana
  local cv = {}
  for _, v in Py.items(r) do cv[#cv + 1] = v end
  local casts = psum(cv)
  local events = {}
  if cls == "Druid" then
    local inn = (s.spirit_regen * (5 - s.cast_regen) * 20 - 0.05 * H.BASE_MANA.Druid * M.lin()) * b2n(M.R("Innervate", "avail") > 0)
    events[#events + 1] = { 0.0, 360.0, inn }
    local avg_cost = mps / max(casts, 1e-9)
    local ctp = {}
    for i, x in ipairs(sp) do ctp[i] = r[x.name] * x.time end
    local ct = psum(ctp) / max(casts, 1e-9)
    local occ = 1 / (10 + 1 / max(casts * 2 * max(ct, 1.5) / 60, 1e-9))
    regen = regen + occ * avg_cost * b2n(M.K("Omen of Clarity", "druid"))
  end
  if key == "restoration-shaman" then
    if truthy(T("Mana Tide Totem")) then events[#events + 1] = { 0.0, 300.0, 362.5 * 4 * M.R("Mana Tide Totem", nil, nil, true) } end   -- 110/166/246/362.5 by rank every 3 s for 12 s (Wowhead Forever +25%, Blizzard, Dec 15)
    local cr = {}
    for i, x in ipairs(sp) do cr[i] = r[x.name] * min(1, x.crit) end
    local crit_rate = psum(cr)
    regen = regen + min(crit_rate, 1 / 6) * 0.02 * s.mana * b2n(T("Water Shield"))
  end
  local t, dt = 0.0, 0.5
  local nxt = {}
  for i, ev in ipairs(events) do nxt[i] = ev[1] end
  while t < 1800 do
    for i, ev in ipairs(events) do
      if t >= nxt[i] then mana = mana + ev[3]; nxt[i] = nxt[i] + ev[2] end
    end
    mana = mana + (regen - mps) * dt
    if mana <= 0 then return t end
    t = t + dt
  end
  return nil
end

function H.priest(s, disc, shield)
  shield = shield or false
  local T = M.Tget(s.tal); local Hp = s.H; local c = s.scrit + 0.01 * T("Holy Specialization", 0)
  local spell, PARTY = H.spell, H.PARTY
  local pi = 0.2 * M.up(15, 180) * b2n(T("Power Infusion"))                  -- spell healing +20% for 15 s; always on the Priest too (Blizzard, live Dec 15)
  local sh = 1 + ({ 0, 0.03, 0.07, 0.10 })[T("Spiritual Healing", 0) + 1] + pi   -- amount healed +3 / 7 / 10% (Forever tooltip)
  local inst = 0.01 * T("Twin Disciplines", 0)                                -- instant heals +5%
  -- Power Word: Shield adds its bonuses (stacking rule): Improved PW:S +7 / 14 / 20% (Forever tooltip), Twin Disciplines
  -- (instant) and Power Infusion (Blizzard, live Dec 15). Spiritual Healing raises the amount healed, not an absorb.
  local pws_m = 1 + ({ 0, 0.07, 0.14, 0.20 })[T("Improved Power Word: Shield", 0) + 1] + inst + pi
  local imp = 1 - 0.05 * T("Improved Healing", 0)                             -- Heal, Greater Heal, Penance, PoM -15%
  local ma = 1 - ({ 0, 0.03, 0.07, 0.10 })[T("Mental Agility", 0) + 1]         -- instant spells cost 3 / 7 / 10% less (Forever tooltip)
  local rh = iff(shield, 0.02 * T("Renewed Hope", 0), 0.0)                    -- +10% crit only while Weakened Soul is on the tank
  local da = 0.05 * T("Divine Aegis", 0)                                      -- crit heals add a 15% shield
  local litany = 0.05 * T("Litany of Light", 0)
  local renew_m = sh + 0.05 * T("Improved Renew", 0) + inst
  local renew_dur = 15
  local gh = (2034 * Ra("Greater Heal") + 0.857 * Hp) * sh * b2n(Ra("Greater Heal") > 0)
  local heal_ = (674 * Ra("Heal") + 0.857 * Hp) * sh * b2n(Ra("Heal") > 0)
  local fh = (846 * Ra("Flash Heal") + 0.429 * Hp) * sh * b2n(Ra("Flash Heal") > 0)
  local lh = (169 * Ra("Lesser Heal") + 0.45 * Hp) * sh * b2n(Ra("Lesser Heal") > 0)
  local df = 0.1 * T("Divine Fury", 0)
  local soul = truthy(T("Soul Warding"))
  local sp = {
    spell("Lesser Heal", lh, 2.5 - df, 75 * Rc("Lesser Heal") * imp, { crit = c + rh, extra = { absorb_on_crit = da * lh * 1.5 } }),
    spell("Heal", heal_, 3.0 - df, 305 * Rc("Heal") * imp, { crit = c + rh, extra = { absorb_on_crit = da * heal_ * 1.5 } }),
    spell("Greater Heal", gh, 3.0 - df, 710 * Rc("Greater Heal") * imp, { crit = c + rh, extra = { absorb_on_crit = da * gh * 1.5 }, mana_back = 0 }),
    spell("Flash Heal", fh, 1.5, 380 * Rc("Flash Heal"), { crit = c + rh, extra = { absorb_on_crit = da * fh * 1.5 } }),
    spell("Renew", (830 * Ra("Renew") + 1.0 * Hp) * renew_m * b2n(Ra("Renew") > 0), 0, 410 * Rc("Renew") * ma,
      { cap = PARTY / renew_dur, crit = c, hot = true }),
    spell("Prayer of Healing", (664 * Ra("Prayer of Healing") + 0.286 * Hp) * sh * b2n(Ra("Prayer of Healing") > 0), 3.0, 1070 * Rc("Prayer of Healing"),
      { targets = PARTY, crit = c, extra = { absorb_on_crit = da * (664 + 0.286 * Hp) * sh * PARTY * 1.5 } }),
    spell("Power Word: Shield", (950 * Ra("Power Word: Shield") + 0.1 * Hp) * b2n(Ra("Power Word: Shield") > 0)
      * pws_m, 0,
      500 * Rc("Power Word: Shield") * ma * iff(soul, 0.4, 1), { cap = iff(soul, PARTY / 15, min(1 / 4, PARTY / 15)), crit = 0.0,
      lo = iff(shield, PARTY / 15, 0.0) }),                                   -- Weakened Soul: once per target per 15 s. Soul Warding: 60% cheaper (Blizzard, Dec 15; was 15%)
    spell("Inner Focus (free crit Greater Heal)", gh * b2n(T("Inner Focus")), 3.0 - df, 0, { cap = H.cap_cd(180), crit = c + rh + 0.25,
      extra = { absorb_on_crit = da * gh * 1.5 } }),
  }
  sp[#sp + 1] = spell("Inner Focus (free crit Prayer of Healing)", (664 * Ra("Prayer of Healing") + 0.286 * Hp) * sh * b2n(Ra("Prayer of Healing") > 0)
    * b2n(T("Inner Focus")), 3.0, 0, { cap = H.cap_cd(180), targets = PARTY, crit = c + 0.25,
    extra = { absorb_on_crit = da * (664 + 0.286 * Hp) * sh * PARTY * 1.5 } })
  if truthy(T("Prayer of Mending")) then
    sp[#sp + 1] = spell("Prayer of Mending", (413 * Ra("Prayer of Mending", true) + 0.429 * Hp) * (sh + inst), 0, 390 * Rc("Prayer of Mending") * imp * ma,
      { cap = 1 / 10, targets = 1, crit = c, extra = { absorb_on_crit = da * (413 + 0.429 * Hp) * (sh + inst) * 1.5 } })
  end
  if truthy(T("Penance")) then
    -- a bolt: heal ranks 268/418/558/850, Wowhead Forever's 134/209/279/425 doubled (Blizzard, Dec 15). Twin Disciplines
    -- adds to Spiritual Healing on it (wowsims/forever's measurements of live logs)
    local pen = (850 * Ra("Penance (heal)", true) + 0.19 * Hp) * (sh + inst)
    sp[#sp + 1] = spell("Penance", pen, 2.0, 385 * Rc("Penance") * imp, { cap = 1 / 12, targets = 3, crit = c + rh,
      extra = { absorb_on_crit = da * pen * 3 * 1.5 } })
  end
  return H.finish(s, sp), { litany = litany }
end

-- riptide = true: the rotation keeps Riptide (talent) up on the tank, so Chain Heal always gets its bonus. SPECS tries
-- both and keeps the better.
function H.shaman(s, riptide)
  local T = M.Tget(s.tal); local Hp = s.H; local c = s.scrit + 0.01 * T("Tidal Mastery", 0)
  local spell, PARTY = H.spell, H.PARTY
  local pur = 1 + 0.02 * T("Purification", 0)
  local pur_ct = 0.1 * T("Purification", 0)                                   -- Healing Wave and Chain Heal cast 0.1 s a rank faster (Blizzard, Dec 15)
  local tf = 1 - 0.02 * T("Tidal Focus", 0)                                   -- healing spells cost 2% a rank less (Blizzard, Dec 15; was 1%)
  riptide = (riptide or false) and truthy(T("Riptide"))
  local hw = (1642 * Ra("Healing Wave") + 0.857 * Hp) * (pur + 0.25 * (T("Healing Way", 0) / 3))
  local ch1 = (506 * Ra("Chain Heal") + 0.714 * Hp) * b2n(Ra("Chain Heal") > 0)
  local sp = {
    spell("Healing Wave", hw, 3.0 - 0.1 * T("Improved Healing Wave", 0) - pur_ct, 620 * Rc("Healing Wave") * tf, { crit = c }),
    spell("Lesser Healing Wave", (841 * Ra("Lesser Healing Wave") + 0.429 * Hp) * pur * b2n(Ra("Lesser Healing Wave") > 0), 1.5,
      380 * Rc("Lesser Healing Wave") * tf, { crit = c }),
    -- Chain Heal: +50% on the first target when Riptide is on it (Blizzard, Dec 15; was 25%), added to Purification; no one else to jump to
    spell("Chain Heal", ch1 * (pur + iff(riptide, 0.5, 0)), 2.5 - pur_ct, 405 * Rc("Chain Heal") * tf, { crit = c }),
    spell("Nature's Swiftness Healing Wave", hw * b2n(T("Nature's Swiftness")), 0, 620 * Rc("Healing Wave") * tf, { cap = H.cap_cd(180), crit = c }),
  }
  if truthy(T("Riptide")) then
    -- Riptide (Blizzard, Dec 15): a tick on application, then 5 in 15 s, each with 20% of healing power; 8 s cooldown. 805
    -- over 15 s at level 60 is the game files' amount (wowsims/forever); Wowhead's 953 is the rank's value at level 68.
    -- Recast early, it only adds its first tick: the running ticks keep their pace (assumed).
    local tick = (805 * Ra("Riptide", true) / 5 + 0.2 * Hp) * pur
    sp[#sp + 1] = spell("Riptide", 6 * tick, 0, 230 * Rc("Riptide") * tf, { cap = 1 / 15, crit = c, hot = true, lo = iff(riptide, 1 / 15, 0.0) })
    sp[#sp + 1] = spell("Riptide (refreshing early)", tick, 0, 230 * Rc("Riptide") * tf, { cap = 1 / 8 - 1 / 15, crit = c, hot = true })
  end
  -- Healing Stream Totem heals the whole party all fight: 11 + 2.2% healing every 2 s, +30% Restorative Totems
  local stream = b2n(Ra("Healing Stream Totem") > 0) * PARTY * (11 * Rc("Healing Stream Totem") + 0.022 * Hp) / 2
    * (1 + 0.1 * T("Restorative Totems", 0)) * pur * (1 + c * 0.5)
  return H.finish(s, sp), { passive_hps = { "Healing Stream Totem", stream },
    passive_mps = 80 * Rc("Healing Stream Totem") * b2n(Ra("Healing Stream Totem") > 0) * (1 - 0.05 * T("Totemic Focus", 0)) / 300 }
end

function H.druid(s)
  local T = M.Tget(s.tal); local Hp = s.H; local c = s.scrit
  local spell, PARTY = H.spell, H.PARTY
  local gon = 1 + 0.02 * T("Gift of Nature", 0)
  local gen = 0.02 * T("Genesis", 0)                                          -- periodic healing
  local splendor = T("Nature's Splendor", 0)
  local rj_dur = 12 + 3 * splendor
  local rj = (776 * Ra("Rejuvenation") + 0.8 * Hp) * b2n(Ra("Rejuvenation") > 0) * rj_dur / 12 * (gon + gen + 0.05 * T("Improved Rejuvenation", 0))
  local rg_dur = 21 + 6 * splendor
  local rg_on = b2n(Ra("Regrowth") > 0)
  local rg_hot = (994 * Ra("Regrowth") + 0.5 * Hp) * rg_on * rg_dur / 21 * (gon + gen)
  local rg_direct = (1055 * Ra("Regrowth") + 0.286 * Hp) * gon * rg_on
  local rg_crit = c + 0.1 * T("Improved Regrowth", 0)
  local bloom = iff(truthy(T("Bloom")), s.spirit * gon, 0)
  local ht = (2369 * Ra("Healing Touch") + 1.0 * Hp) * gon
  local sp = {
    spell("Healing Touch", ht, 3.5 - 0.1 * T("Naturalist", 0), 840 * Rc("Healing Touch") * (1 - 0.02 * T("Tranquil Spirit", 0)), { crit = c }),
    spell("Rejuvenation", (rj + bloom) * b2n(rj > 0), 0, 360 * Rc("Rejuvenation"), { cap = PARTY / rj_dur, crit = c, hot = true }),
    spell("Regrowth", (rg_direct + rg_hot + bloom) * rg_on, 2.0, 525 * Rc("Regrowth"), { cap = PARTY / rg_dur, crit = rg_crit }),
    spell("Regrowth (refreshing early)", rg_direct, 2.0, 525 * Rc("Regrowth"), { crit = rg_crit }),
    spell("Nature's Swiftness Healing Touch", ht * b2n(T("Nature's Swiftness")), 0, 840 * Rc("Healing Touch"), { cap = H.cap_cd(180), crit = c }),
    spell("Tranquility", PARTY * 5 * (291 * Ra("Tranquility") + 0.067 * Hp) * (gon + gen) * b2n(Ra("Tranquility") > 0), 10.0, 925 * Rc("Tranquility"),
      { cap = H.cap_cd(300), crit = c }),
  }
  if truthy(T("Wild Growth")) then
    sp[#sp + 1] = spell("Wild Growth", (769 * Ra("Wild Growth", true) + 0.462 * Hp) * (gon + gen), 3.0 - 0.1 * T("Naturalist", 0), 1050 * Rc("Wild Growth"),
      { cap = 1 / 6, targets = PARTY, crit = c, hot = true })
  end
  if truthy(T("Swiftmend")) then
    -- a full Rejuvenation's worth, 15 s cooldown
    sp[#sp + 1] = spell("Swiftmend", rj, 0, 0.2 * H.BASE_MANA.Druid * M.lin(), { cap = 1 / 15, crit = c })
  end
  return H.finish(s, sp), {}
end

-- key -> list of spec functions (Python: a function or a list of them)
H.SPECS = { ["holy-paladin"] = { H.paladin, function(s) return H.paladin(s, true) end,
    function(s) return H.paladin(s, false, true) end, function(s) return H.paladin(s, true, true) end },
  ["holy-priest"] = { function(s) return H.priest(s, false) end },
  ["discipline-priest"] = { function(s) return H.priest(s, true) end, function(s) return H.priest(s, true, true) end },
  ["restoration-shaman"] = { H.shaman, function(s) return H.shaman(s, true) end },
  ["restoration-druid"] = { H.druid } }
