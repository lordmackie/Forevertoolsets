-- Forever Toolset model: port of site/calc/py/heal.py (healer HPS and time until out of mana).
-- Ported so far: the shared part (stats, spell, finish, best_rotation, oom) and the Holy Paladin spell list.
-- H.SPECS only lists ported healing specs; the engine reports the healer role as not ported for the others.
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff, psum = Py.truthy, Py.b, Py.iff, Py.sum
local max, min = math.max, math.min

local H = {}
ns.Heal = H

H.FIGHT = 120.0
H.PARTY = 1
H.BASE_MANA = { Paladin = 1512, Priest = 1436, Shaman = 1240, Druid = 1244 }
H.REGEN = { Paladin = { 15, 5 }, Priest = { 13, 4 }, Shaman = { 15, 5 }, Druid = { 15, 5 } }
H.SPELL_CRIT = { Paladin = { 3.3, 54 }, Priest = { 0.8, 59.2 }, Shaman = { 2.3, 59.2 }, Druid = { 1.8, 60 } }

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

function H.stats(key)
  local s = M.char(key)
  local T = M.Tget(s.tal)
  local cls = s.cls
  local imult = 1 + 0.02 * (T("Divine Intellect", 0) + T("Mental Strength", 0) + T("Ancestral Knowledge", 0) + T("Heart of the Wild", 0))
  s.intellect = s.intellect * imult
  s.spirit = s.spirit * (1 + 0.05 * T("Living Spirit", 0))
  M.CLS[1] = cls:lower()
  if cls == "Paladin" then s.mp5 = s.mp5 + 40 * M.R("Blessing of Wisdom", nil, "paladin") end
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

function H.paladin(s)
  local T = M.Tget(s.tal); local Hp = s.H; local c = s.scrit
  local spell = H.spell
  local hl_m = 1 + 0.04 * T("Healing Light", 0)
  local cm = 1 + 0.5 * (1 + 0.1 * T("Holy Power", 0))
  local illum = 0.1 * T("Illumination", 0)
  local hs_on = b2n(T("Holy Shock"))
  local hs_heal = (320 * Ra("Holy Shock", true) + 0.429 * Hp) * hl_m * hs_on
  local hs_cost = 325 * Rc("Holy Shock") * (1 - 0.02 * T("Benediction", 0))
  local lv = (720 * Ra("Light's Vigil", true) + 0.143 * Hp) * b2n(T("Light's Vigil")) * hs_on
  local bl = 0.15 * T("Boundless Light", 0)
  local sp = {
    spell("Holy Light", (1609 * Ra("Holy Light") + 0.714 * Hp) * hl_m, 2.5, 660 * Rc("Holy Light"),
      { crit = c, cm = cm, mana_back = illum * 660 * Rc("Holy Light") }),
    spell("Flash of Light", (316 * Ra("Flash of Light") + 0.429 * Hp) * hl_m * b2n(Ra("Flash of Light") > 0), 1.5, 140 * Rc("Flash of Light"),
      { crit = c, cm = cm, mana_back = illum * 140 * Rc("Flash of Light") }),
    spell("Holy Shock", hs_heal, 0, hs_cost, { cap = 1 / 10, crit = c + bl, cm = cm, mana_back = illum * 325 * Rc("Holy Shock") }),
    spell("Light's Vigil + Holy Shock", 0, 1.5 + 1.5, 1340 * Rc("Light's Vigil") + hs_cost, { cap = 1 / 6, crit = c + bl, cm = cm,
      mana_back = illum * (1340 * Rc("Light's Vigil") + 325 * Rc("Holy Shock")), extra = {} }),
    spell("Divine Favor (crit Holy Light)", (1609 * Ra("Holy Light") + 0.714 * Hp) * hl_m * b2n(T("Divine Favor")), 2.5,
      660 * Rc("Holy Light") + 0.04 * 1512 * M.lin(), { cap = H.cap_cd(120), crit = 1.0, cm = cm, mana_back = illum * 660 * Rc("Holy Light") }),
  }
  local vig = sp[4]; vig.heal = (hs_heal + H.PARTY * lv) * b2n(T("Light's Vigil"))
  return H.finish(s, sp), { infusion = T("Infusion of Light", 0) }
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
    local inn = (s.spirit_regen * (5 - s.cast_regen) * 20 - 0.05 * 1244 * M.lin()) * b2n(M.R("Innervate", "avail") > 0)
    events[#events + 1] = { 0.0, 360.0, inn }
    local avg_cost = mps / max(casts, 1e-9)
    local ctp = {}
    for i, x in ipairs(sp) do ctp[i] = r[x.name] * x.time end
    local ct = psum(ctp) / max(casts, 1e-9)
    local occ = 1 / (10 + 1 / max(casts * 2 * max(ct, 1.5) / 60, 1e-9))
    regen = regen + occ * avg_cost * b2n(M.K("Omen of Clarity", "druid"))
  end
  if key == "restoration-shaman" then
    if truthy(T("Mana Tide Totem")) then events[#events + 1] = { 0.0, 300.0, 290 * 4 * M.R("Mana Tide Totem", nil, nil, true) } end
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

-- key -> list of spec functions (Python: a function or a list of them). Only ported specs are listed.
H.SPECS = { ["holy-paladin"] = { H.paladin } }
