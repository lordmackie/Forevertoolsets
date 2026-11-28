-- Forever Toolset model: port of site/calc/py/ret60.py (Retribution / Holy Paladin damage).
-- Only the parts the calculator runs: talents_effects, char_stats, tables, dps/_dps and apply_level. Python module
-- globals are fields of R6 (= ns.Ret60); apply_level rewrites them for the level like the Python does.
local _, ns = ...
local Py = ns.Py
local truthy, b2n, iff, psum = Py.truthy, Py.b, Py.iff, Py.sum
local max, min = math.max, math.min

local R6 = {}
ns.Ret60 = R6

R6.DOT_CRIT = false
R6.BASE = Py.od()
for _, kv in ipairs({ { "strength", 105 }, { "agility", 65 }, { "stamina", 100 }, { "intellect", 70 }, { "spirit", 82 } }) do
  Py.set(R6.BASE, kv[1], kv[2])
end
R6.BASE_HP = 1381
-- BASE_MANA, BASE_MELEE_CRIT, AGI_PER_CRIT, BASE_SPELL_CRIT, INT_PER_SCRIT: set by apply_level from the paladin table
-- Paladin.lua passes (the model's BASE_MANA, MELEE_BASE_CRIT, AGI_CRIT, SPELL_CRIT)

R6.HOLY_STRIKE = { pct = 0.50, flat = 109, cd = 10, mana = 20, coef = 0.429 }
R6.JOC = { dmg = 202.5, coef = 0.429 }
R6.SOC = { pct = 0.70, ppm = 7.0, coef = 0.20, mana = 210 }
R6.SOR = { per_swing = (2068 / 87 + 2068 / 25) / 2, coef = (0.0765 + 0.12) / 2, mana = 200 }
R6.JOR = { dmg = 195, coef = 0.5 }
R6.JOTC_BONUS = 161 * 1.15
R6.EXORCISM = { dmg = 518, coef = 0.43, cd = 15, mana = 345 }
R6.CONSEC = { dmg = 96 + 216, coef = 0.333, cd = 8, mana = 565 }
R6.HOW = { dmg = 513.5, coef = 0.43, cd = 6, mana = 425 }
R6.JUDGE_MANA = nil   -- 0.06 * BASE_MANA, set by apply_level
R6.JOTC_MANA = 160
R6.BLESSING_OF_MIGHT_AP = 133
R6.BOSS_ARMOR = 3731
R6.ARMOR_MULT = 1 - R6.BOSS_ARMOR / (R6.BOSS_ARMOR + 400 + 85 * 60)
R6.TARGETS = {
  boss = { miss = 9, dodge = 6.5, glance = 0.40, crit_sup = 1.8, spell_miss = 17, armor_mult = R6.ARMOR_MULT },
  elite = { miss = 5, dodge = 5, glance = 0.10, crit_sup = 0, spell_miss = 4, armor_mult = 1 - 3400 / (3400 + 400 + 85 * 60) },
}
R6.TGT = R6.TARGETS.boss

R6.LEVEL = 60
R6.POOL_SCALE = 1.0
R6.HS_ON, R6.J_ON = true, true
R6.MODE = "elite"

-- t: talent -> ranks taken
function R6.talents_effects(t)
  local function T(n, d) local v = t[n] if v == nil then return d end return v end
  local e = { crit = 0, hit = 0, spell_hit = 0, dmg = 1.0, str_mult = 1.0, int_mult = 1.0, seal_mult = 1.0,
    hs_mult = 1.0, judge_cd = 10, mana_instant = 1.0, sanct = 0, cotl = 0, exo_cd = R6.EXORCISM.cd,
    holy_cost = 1.0, vengeance = 0, unsealed = false, soc = false, sacred_arbiter = false }
  e.crit = e.crit + 2 * T("Conviction", 0)
  e.hit = e.hit + T("Precision", 0)
  e.spell_hit = e.spell_hit + 4 * T("Divine Precision", 0)
  e.dmg = e.dmg * (1 + 0.02 * T("Two-Handed Weapon Specialization", 0))
  e.str_mult = e.str_mult + 0.02 * T("Divine Strength", 0)
  e.int_mult = e.int_mult + 0.02 * T("Divine Intellect", 0)
  e.seal_mult = e.seal_mult + 0.03 * T("Improved Seals", 0)
  e.judge_cd = e.judge_cd - T("Improved Judgement", 0)
  e.mana_instant = e.mana_instant - 0.02 * T("Benediction", 0)
  e.reverence = 0.15 * T("Reverence", 0)
  e.sanct = T("Sanctified Judgement", 0) / 3
  e.cotl = 0.12 * T("Champion of the Light", 0)
  e.exo_cd = R6.EXORCISM.cd * (1 - 0.165 * T("Purifying Power", 0))
  e.holy_cost = 1 - 0.2 * T("Holy Conduit", 0)
  e.vengeance = 0.01 * T("Vengeance", 0)
  e.unsealed = T("Unsealed Wrath", 0) > 0
  e.soc = T("Seal of Command", 0) > 0
  e.sacred_arbiter = T("Sacred Arbiter", 0) > 0
  return e
end

local CS_KEYS = { "strength", "agility", "stamina", "intellect", "spirit", "attack_power", "crit", "hit",
  "haste", "expertise", "spell_power", "spell_damage", "holy_damage", "spell_healing", "mp5", "armor", "weapon_dps" }

-- The Retribution model's stats (the Paladin's stats step for its damage rotations). blessing: "might" (nil), "kings"
-- or "none" (the Unbuffed column)
function R6.char_stats(gear_stats, tal, blessing)
  blessing = blessing or "might"
  local s = {}
  for _, k in ipairs(CS_KEYS) do s[k] = 0.0 end
  for k, v in Py.items(R6.BASE) do s[k] = s[k] + v end
  for k, v in pairs(gear_stats) do if s[k] ~= nil then s[k] = s[k] + v end end
  if blessing == "kings" then
    for _, k in ipairs({ "strength", "agility", "stamina", "intellect", "spirit" }) do s[k] = s[k] * 1.10 end
  end
  s.strength = s.strength * tal.str_mult; s.intellect = s.intellect * tal.int_mult
  s.ap = 3 * R6.LEVEL - 20 + 2 * s.strength + s.attack_power + iff(blessing == "might", R6.BLESSING_OF_MIGHT_AP, 0)
  s.sp = s.spell_power + s.spell_damage + s.holy_damage + s.spell_healing / 3 + tal.cotl * s.intellect
  s.mcrit = (R6.BASE_MELEE_CRIT + s.agility / R6.AGI_PER_CRIT + s.crit + tal.crit) / 100
  s.scrit = (R6.BASE_SPELL_CRIT + s.intellect / R6.INT_PER_SCRIT + s.crit + tal.crit) / 100
  s.mana = R6.BASE_MANA + 15 * s.intellect
  return s
end

function R6.tables(s, tal)
  local TGT = R6.TGT
  local miss = max(0, TGT.miss - s.hit - tal.hit) / 100
  local dodge = max(0, TGT.dodge - s.expertise) / 100
  local glance = TGT.glance
  local crit_w = max(0, min(s.mcrit - TGT.crit_sup / 100, 1 - miss - dodge - glance))
  local hit_w = 1 - miss - dodge - glance - crit_w
  local crit_y = max(0, min(s.mcrit - TGT.crit_sup / 100, 1 - miss - dodge))
  local hit_y = 1 - miss - dodge - crit_y
  local spell_hit = 1 - max(0.01, TGT.spell_miss / 100 - (s.hit + tal.hit) / 100 - tal.spell_hit / 100)
  return { miss = miss, dodge = dodge, glance = glance, crit_w = crit_w, hit_w = hit_w, crit_y = crit_y, hit_y = hit_y, spell_hit = spell_hit }
end

local _dps

function R6.dps(gear_stats, speed, tal, rot, fight, blessing, detail, target)
  R6.TGT = R6.TARGETS[target or "boss"]
  local r = { pcall(_dps, gear_stats, speed, tal, rot, fight or 180.0, blessing or "might", detail) }
  R6.TGT = R6.TARGETS.boss
  if not r[1] then error(r[2], 0) end
  return unpack(r, 2, 6)
end

-- Expected-value DPS for a rotation rot (table of switches). Returns dps (and breakdown, stats, tables, extra with detail).
_dps = function(gear_stats, speed, tal, rot, fight, blessing, detail)
  local TGT = R6.TGT
  local s = R6.char_stats(gear_stats, tal, blessing)
  local T = R6.tables(s, tal)
  local haste = 1 + s.haste / 100
  local swing_t = speed / haste
  local swings = fight / swing_t
  local wdmg = s.weapon_dps * speed + s.ap / 14 * speed
  local sp = s.sp
  local jotc = iff(truthy(rot.jotc), R6.JOTC_BONUS, 0)
  local crits_per_s = (swings * (T.crit_w) + (fight / R6.HOLY_STRIKE.cd) * T.crit_y) / fight
  local veng = iff(truthy(tal.vengeance), tal.vengeance * 5 * (1 - math.exp(-crits_per_s * 30)), 0)
  local mult = tal.dmg * (1 + veng)
  local br = Py.od()
  local white = swings * wdmg * TGT.armor_mult * (T.hit_w + iff(TGT.glance > 0.2, 0.65, 0.95) * T.glance + 2 * T.crit_w)
  Py.set(br, "Melee swings", white * mult)
  local landed_y = T.hit_y + T.crit_y
  local landed_w = T.hit_w + T.crit_w + T.glance
  local seal = Py.get(rot, "seal", "command")
  -- Python: rot.get('twist') and tal['unsealed'] and tal['soc']
  local twist = rot.twist
  if truthy(twist) then twist = tal.unsealed; if twist then twist = tal.soc end end
  if (seal == "command" or truthy(twist)) and tal.soc then
    local p = R6.SOC.ppm * speed / 60
    local procs = swings * landed_w * p
    local per = (R6.SOC.pct * wdmg + R6.SOC.coef * (sp + jotc)) * tal.seal_mult
    Py.set(br, "Seal of Command", procs * per * (1 + T.crit_y / max(landed_y, 1e-9)) * mult)
  end
  if seal == "righteousness" or truthy(twist) then
    local per = (R6.SOR.per_swing * speed / 3.0 + R6.SOR.coef * (sp + jotc)) * tal.seal_mult
    Py.set(br, "Seal of Righteousness", swings * landed_w * per * mult)
  end
  local HS = R6.HOLY_STRIKE
  local hs_n = iff(R6.HS_ON, fight / HS.cd, 0.0)
  local hs = (HS.pct * wdmg * TGT.armor_mult + HS.flat + HS.coef * (sp + jotc)) * iff(tal.sacred_arbiter, 1.2, 1)
  Py.set(br, "Holy Strike", hs_n * hs * (T.hit_y + 2 * T.crit_y) * mult)
  local j_n = iff(R6.J_ON, fight / tal.judge_cd, 0.0)
  local jd
  if seal == "command" then jd = R6.JOC.dmg + R6.JOC.coef * (sp + jotc) else jd = R6.JOR.dmg + R6.JOR.coef * (sp + jotc) end
  jd = jd * tal.seal_mult
  Py.set(br, "Judgement", j_n * jd * (T.hit_y + 2 * T.crit_y) * mult)
  local mana_spent = 0.0
  local seal_cost = iff(seal == "command", R6.SOC.mana, R6.SOR.mana) * tal.mana_instant
  local seal_casts = fight / 30
  if truthy(twist) then seal_casts = fight / (3 * swing_t) end
  mana_spent = mana_spent + seal_casts * seal_cost
  if truthy(rot.jotc) then mana_spent = mana_spent + R6.JOTC_MANA * tal.mana_instant end
  mana_spent = mana_spent + (j_n * R6.JUDGE_MANA * tal.mana_instant - j_n * tal.sanct * 0.6 * seal_cost)
  mana_spent = mana_spent + hs_n * HS.mana * tal.mana_instant
  local extra = {}
  if truthy(rot.exorcism) and truthy(rot.undead) then
    local n = fight / tal.exo_cd
    local d = (R6.EXORCISM.dmg + R6.EXORCISM.coef * (sp + jotc)) * T.spell_hit * (1 + 0.5 * s.scrit) * mult
    extra[#extra + 1] = { "Exorcism", n, d, R6.EXORCISM.mana * tal.mana_instant * tal.holy_cost }
  end
  if truthy(rot.consecration) then
    local C = R6.CONSEC
    local n = fight / C.cd
    local d = (C.dmg + C.coef * sp) * T.spell_hit * mult * min(Py.get(rot, "n", 1), 4) * iff(R6.DOT_CRIT, 1 + 0.5 * s.scrit, 1)
    extra[#extra + 1] = { "Consecration", n, d, C.mana * tal.mana_instant * tal.holy_cost }
  end
  if truthy(rot.how) then
    local n = fight * 0.2 / R6.HOW.cd
    local d = (R6.HOW.dmg + R6.HOW.coef * (sp + jotc)) * T.spell_hit * (1 + 0.5 * s.scrit) * mult
    extra[#extra + 1] = { "Hammer of Wrath", n, d, R6.HOW.mana * tal.mana_instant * tal.holy_cost }
  end
  local gcds = fight / 1.5 - hs_n - seal_casts - iff(truthy(rot.jotc), 1, 0)
  local avail = s.mana * R6.POOL_SCALE + s.mp5 / 5 * fight
    + min(1.0, Py.get(rot, "oo5sr", 0.15) + Py.get(tal, "reverence", 0)) * fight * (15 + s.spirit / 5) / 2
  local budget = avail - mana_spent
  for _, x in ipairs(Py.sorted(extra, function(a, b) return -a[3] < -b[3] end)) do
    local name, n, d, cost = x[1], x[2], x[3], x[4]
    local use
    if cost > 0 then use = max(0.0, min(n, budget / cost, gcds)) else use = min(n, gcds) end
    Py.set(br, name, use * d)
    budget = budget - use * cost; gcds = gcds - use
  end
  local vals = {}
  for _, v in Py.items(br) do vals[#vals + 1] = v end
  local total = psum(vals)
  if detail then
    local out = Py.od()
    for k, v in Py.items(br) do Py.set(out, k, v / fight) end
    return total / fight, out, s, T, { mana_left = budget, veng = veng, gcds_left = gcds, seal_casts = seal_casts }
  end
  return total / fight
end

-- ---------------- level scaling (Python: apply_level; the originals are this file's level-60 values) ----------------
local function deep(t) if type(t) ~= "table" then return t end local o = {} for k, v in pairs(t) do o[k] = deep(v) end return o end
-- BASE_MANA, AGI and INT come from apply_level's first paladin table (Python: _ORIG, taken on the first call)
local O = { BASE = deep(R6.BASE), HOLY_STRIKE = deep(R6.HOLY_STRIKE), JOC = deep(R6.JOC), SOC = deep(R6.SOC), SOR = deep(R6.SOR),
  JOR = deep(R6.JOR), EXORCISM = deep(R6.EXORCISM), CONSEC = deep(R6.CONSEC), HOW = deep(R6.HOW), BASE_HP = R6.BASE_HP,
  JOTC = R6.JOTC_BONUS, BOM = R6.BLESSING_OF_MIGHT_AP, TARGETS = deep(R6.TARGETS) }
local function update(t, src) for k, v in pairs(src) do t[k] = v end end

-- Rescale the level-60 constants to level (R: rank share of a paladin spell, lin: level scale; pal: the Paladin's
-- level-60 BASE_MANA, BASE_MELEE_CRIT, AGI_PER_CRIT, BASE_SPELL_CRIT and INT_PER_SCRIT, from the model's tables)
function R6.apply_level(level, R, lin, pal)
  if O.BASE_MANA == nil then O.BASE_MANA, O.AGI, O.INT = pal.BASE_MANA, pal.AGI_PER_CRIT, pal.INT_PER_SCRIT end
  R6.LEVEL = level
  R6.BASE_MELEE_CRIT, R6.BASE_SPELL_CRIT = pal.BASE_MELEE_CRIT, pal.BASE_SPELL_CRIT
  for k_, t in pairs(R6.TARGETS) do
    for k in pairs(t) do t[k] = nil end
    update(t, O.TARGETS[k_])
  end
  local function p(n, m, talent) return R(n, m or "amt", "paladin", talent or false) end
  R6.HS_ON, R6.J_ON = p("Holy Strike", "avail") > 0, p("Judgement", "avail") > 0
  for k, v in Py.items(O.BASE) do Py.set(R6.BASE, k, 20 + (v - 20) * (level - 1) / 59) end
  update(R6.HOLY_STRIKE, { flat = O.HOLY_STRIKE.flat * p("Holy Strike"), mana = O.HOLY_STRIKE.mana * p("Holy Strike", "cost") })
  update(R6.JOC, { dmg = O.JOC.dmg * p("Seal of Command") })
  update(R6.SOC, { mana = O.SOC.mana * p("Seal of Command", "cost") })
  update(R6.SOR, { per_swing = O.SOR.per_swing * p("Seal of Righteousness", "cost"), mana = O.SOR.mana * p("Seal of Righteousness", "cost") })
  update(R6.JOR, { dmg = O.JOR.dmg * p("Seal of Righteousness", "cost") })
  update(R6.EXORCISM, { dmg = O.EXORCISM.dmg * p("Exorcism"), mana = O.EXORCISM.mana * p("Exorcism", "cost") })
  update(R6.CONSEC, { dmg = O.CONSEC.dmg * p("Consecration") * b2n(p("Consecration", "avail") > 0), mana = O.CONSEC.mana * p("Consecration", "cost") })
  update(R6.HOW, { dmg = O.HOW.dmg * p("Hammer of Wrath"), mana = O.HOW.mana * p("Hammer of Wrath", "cost") })
  R6.BASE_HP, R6.BASE_MANA = O.BASE_HP * lin(), O.BASE_MANA * lin()
  R6.AGI_PER_CRIT, R6.INT_PER_SCRIT = O.AGI * max(0.2, level / 60), O.INT * max(0.2, level / 60)
  R6.JOTC_BONUS = O.JOTC * p("Seal of the Crusader") * b2n(p("Seal of the Crusader", "avail") > 0)
  R6.JUDGE_MANA = 0.06 * R6.BASE_MANA
  R6.JOTC_MANA = 160 * p("Seal of the Crusader", "cost")
  R6.BLESSING_OF_MIGHT_AP = O.BOM * p("Blessing of Might")
  local boss, elite = 3731 * (level + 3) / 63, 3400 * level / 60
  R6.ARMOR_MULT = 1 - boss / (boss + 400 + 85 * level)
  R6.TARGETS.boss.armor_mult = R6.ARMOR_MULT
  R6.TARGETS.elite.armor_mult = 1 - elite / (elite + 400 + 85 * level)
  if R6.MODE ~= "chart" then update(R6.TARGETS.boss, R6.TARGETS.elite) end
  R6.TGT = R6.TARGETS.boss
end
