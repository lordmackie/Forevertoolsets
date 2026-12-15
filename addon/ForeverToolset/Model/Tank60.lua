-- Forever Toolset model: port of site/calc/py/tank60.py (Protection Paladin tank: threat, damage, damage taken).
-- Only the parts the calculator runs: talents_effects, char_stats, defense_table, dr_armor, tank and apply_level.
-- Python module globals are fields of T6 (= ns.Tank60); apply_level rewrites them for the level like the Python does.
local _, ns = ...
local Py = ns.Py
local truthy, b2n, iff, psum = Py.truthy, Py.b, Py.iff, Py.sum
local max, min = math.max, math.min

local T6 = {}
ns.Tank60 = T6

T6.DOT_CRIT = false
T6.BASE = Py.od()
for _, kv in ipairs({ { "strength", 105 }, { "agility", 65 }, { "stamina", 100 }, { "intellect", 70 }, { "spirit", 82 } }) do
  Py.set(T6.BASE, kv[1], kv[2])
end
-- base health at levels 1 to 60 (the model's table, sources in tables.json's _notes)
T6.BASE_HEALTH = ns.ModelData.model.BASE_HEALTH.Paladin
T6.BASE_HP = nil          -- BASE_HEALTH at the level, set by apply_level
-- BASE_MANA, BASE_MELEE_CRIT, AGI_PER_CRIT, BASE_SPELL_CRIT, INT_PER_SCRIT, BASE_DODGE: set by apply_level from the paladin
-- table Paladin.lua passes (the model's BASE_MANA, MELEE_BASE_CRIT, AGI_CRIT, SPELL_CRIT, BASE_DODGE); base dodge is flat
-- at every level; the crit values stay at level 60
-- (char_stats scales agility and intellect per 1% crit with the level)
T6.STAMINA_HEALTH = nil   -- M.stamina_health (health from Stamina), set by apply_level from the same table
T6.KINGS = 1.10
T6.DEVOTION = 735

T6.HOLY_STRIKE = { pct = 0.50, flat = 109, coef = 0.429, cd = 10, mana = 20 }
T6.HOLY_SHIELD = { dmg = 181, coef = 0.05, cd = 10, charges = 4, block = 30, mana = 240 }
T6.CONSEC = { dmg = 96 + 216, coef = 0.333, cd = 8, mana = 565 }
T6.SEALS = {
  righteousness = { swing = (2068 / 87 + 2068 / 25) / 2, swing_coef = (0.0765 + 0.12) / 2, speed_scaled = true,
    judge = 195, judge_coef = 0.5, mana = 200 },
  fury = { swing = 29, swing_coef = 0.05, speed_scaled = false, judge = 143.5, judge_coef = 0.429, mana = 200, absorb = 1.0 },   -- Dec 7 notes
}
T6.SEAL_ORDER = { "righteousness", "fury" }      -- Python dict order of SEALS
T6.JUDGE_MANA = nil   -- 0.06 * BASE_MANA, set by apply_level
T6.JOTC_MANA = 160

T6.TARGETS = {
  boss = { level = 63, armor = 3731, swing = 5000, speed = 2.0, miss = 9, dodge = 6.5, parry = 14, glance = 0.40,
    glance_mult = 0.65, crit_sup = 1.8, spell_miss = 17, skill_diff = 15 },
  elite = { level = 60, armor = 3400, swing = 2000, speed = 2.0, miss = 5, dodge = 5, parry = 5, glance = 0.10,
    glance_mult = 0.95, crit_sup = 0, spell_miss = 4, skill_diff = 0 },
}

T6.JOTC = 161 * 1.15
T6.LEVEL = 60
T6.POOL_SCALE = 1.0
T6.HS_ON, T6.J_ON, T6.RF_ON = true, true, true
T6.MODE = "elite"

function T6.talents_effects(t)
  local function g(n, d) local v = t[n] if v == nil then return d end return v end
  return {
    redoubt = 6 * g("Redoubt", 0), shield_spec_bv = 0.15 * g("Shield Specialization", 0),
    shield_spec_mana = 0.5 * g("Shield Specialization", 0), toughness = 0.02 * g("Toughness", 0),
    swift = g("Swift Judgement", 0) > 0 and g("Templar's Bulwark", 0) > 0,
    irf = 0.04 * g("Improved Righteous Fury", 0), defense = 4 * g("Anticipation", 0),
    holy_shield = g("Holy Shield", 0) > 0, reckoning = 0.08 * g("Reckoning", 0),
    iron_creed = 0.10 * g("Iron Creed", 0), iron_creed_dr = 0.02 * g("Iron Creed", 0),
    shieldsworn = g("Shieldsworn", 0) > 0, hit = g("Precision", 0), parry = g("Deflection", 0),
    crit = 2 * g("Conviction", 0), str_mult = 0.02 * g("Divine Strength", 0), int_mult = 0.02 * g("Divine Intellect", 0),
    seal_mult = 0.03 * g("Improved Seals", 0), judge_cd = 10 - g("Improved Judgement", 0),
    mana_instant = 1 - 0.02 * g("Benediction", 0), holy_cost = 1 - 0.2 * g("Holy Conduit", 0),
    spell_hit = 4 * g("Divine Precision", 0), reverence = 0.15 * g("Reverence", 0),
    sanct = g("Sanctified Judgement", 0) / 3, consec_ground = 0.05 * g("Consecrated Ground", 0),
    two_hand = 0,
  }
end

local CS_KEYS = { "strength", "agility", "stamina", "intellect", "spirit", "attack_power", "crit", "hit",
  "haste", "expertise", "spell_power", "spell_damage", "holy_damage", "spell_healing", "mp5",
  "armor", "weapon_dps", "defense", "dodge", "parry", "block", "block_rating", "hp5" }

-- The tank's stats (the Paladin's stats step for Protection). buffs false: no Blessing of Kings or Devotion Aura
function T6.char_stats(gear, tal, buffs)
  if buffs == nil then buffs = true end
  local s = {}
  for _, k in ipairs(CS_KEYS) do s[k] = 0.0 end
  for k, v in Py.items(T6.BASE) do s[k] = s[k] + v end
  for k, v in pairs(gear) do if s[k] ~= nil then s[k] = s[k] + v end end
  if buffs then
    for _, k in ipairs({ "strength", "agility", "stamina", "intellect", "spirit" }) do s[k] = s[k] * T6.KINGS end
  end
  s.strength = s.strength * (1 + tal.str_mult); s.intellect = s.intellect * (1 + tal.int_mult)
  s.hp = T6.BASE_HP + T6.STAMINA_HEALTH(s.stamina)
  s.mana = T6.BASE_MANA + 15 * s.intellect
  s.armor_total = s.armor * (1 + tal.toughness) + 2 * s.agility + iff(buffs, T6.DEVOTION, 0)
  s.defense_skill = 5 * T6.LEVEL + s.defense + tal.defense
  s.ap = 3 * T6.LEVEL - 20 + 2 * s.strength + s.attack_power
  s.sp = s.spell_power + s.spell_damage + s.holy_damage + s.spell_healing / 3
  local lv = max(0.2, T6.LEVEL / 60)
  s.mcrit = (T6.BASE_MELEE_CRIT + s.agility / T6.agi_per_pct() + s.crit + tal.crit) / 100
  s.scrit = (T6.BASE_SPELL_CRIT + s.intellect / (T6.INT_PER_SCRIT * lv) + s.crit + tal.crit) / 100
  s.block_value = (s.block + s.strength / 20) * (1 + tal.shield_spec_bv)
  return s
end

-- Agility per 1% melee crit, and per 1% dodge, at LEVEL: the level-60 value falling with level (floor 0.2 x)
function T6.agi_per_pct()
  return T6.AGI_PER_CRIT * max(0.2, T6.LEVEL / 60)
end

-- Attack table of the mob hitting the tank (one roll)
function T6.defense_table(s, tal, tgt, hs_uptime, redoubt_uptime)
  local LEVEL = T6.LEVEL
  local d = (s.defense_skill - 5 * LEVEL) * 0.04 - tgt.skill_diff * 0.04
  local miss = 5 + d
  local dodge = T6.BASE_DODGE + s.agility / T6.agi_per_pct() + s.dodge + d
  local parry = 5 + s.parry + tal.parry + d
  local block = 5 + s.block_rating + d + hs_uptime * T6.HOLY_SHIELD.block + redoubt_uptime * tal.redoubt
  local crit = max(0.0, 5 + tgt.skill_diff * 0.04 - (s.defense_skill - 5 * LEVEL) * 0.04)
  local crush = iff(tgt.level - LEVEL >= 3, 15.0, 0.0)
  local order = { { "miss", miss }, { "dodge", dodge }, { "parry", parry }, { "block", block }, { "crit", crit }, { "crush", crush } }
  local left, t = 100.0, {}
  for _, kv in ipairs(order) do
    local v = max(0.0, min(kv[2], left)); t[kv[1]] = v / 100; left = left - v
  end
  t.hit = left / 100
  t.avoid_block_sum = miss + dodge + parry + block
  return t
end

function T6.dr_armor(armor, attacker_level)
  return min(0.75, armor / (armor + 400 + 85 * attacker_level))
end

-- w: weapon (speed, dps). Returns per-second numbers for the scenario.
function T6.tank(gear, w, tal, seal, fight, scenario, n, detail, force_consec, jotc)
  seal = seal or "righteousness"; fight = fight or 180.0; scenario = scenario or "boss"; n = n or 1
  local HS, HSH, C = T6.HOLY_STRIKE, T6.HOLY_SHIELD, T6.CONSEC
  local tgt = T6.TARGETS[scenario]
  local s = T6.char_stats(gear, tal)
  local sp = s.sp
  local swings_in = n / tgt.speed
  local hs_up = iff(tal.holy_shield, 1.0, 0.0)
  local red_up = 0.0
  local tb, blocks
  for _ = 1, 4 do
    tb = T6.defense_table(s, tal, tgt, hs_up, red_up)
    local landed = swings_in * (1 - tb.miss - tb.dodge - tb.parry)
    blocks = swings_in * tb.block
    local hs_blocks_wanted = swings_in * min(tb.block, 1)
    local hs_cap = HSH.charges / HSH.cd
    if tal.holy_shield and hs_blocks_wanted > hs_cap then hs_up = hs_cap / hs_blocks_wanted end
    local procs = 0.10 * landed
    red_up = iff(truthy(tal.redoubt), min(1.0, procs * min(10.0, 5 / max(blocks, 1e-6))), 0.0)
  end
  tb = T6.defense_table(s, tal, tgt, hs_up, red_up)
  blocks = swings_in * tb.block
  local hs_blocks = iff(tal.holy_shield, min(blocks, HSH.charges / HSH.cd), 0.0)
  local raw = tgt.swing * (1 - T6.dr_armor(s.armor_total, tgt.level))
  local ic_up = iff(tal.shieldsworn, 1.0, 0.6)
  local red = tal.irf + tal.iron_creed_dr * ic_up
  local per_swing = raw * (tb.hit + 2 * tb.crit + 1.5 * tb.crush) + tb.block * max(0.0, raw - s.block_value)
  local dtps = swings_in * per_swing * (1 - red)

  local hit = s.hit + tal.hit
  local miss = max(0.0, tgt.miss - hit) / 100
  local dodge = max(0.0, tgt.dodge - s.expertise) / 100
  local parry = tgt.parry / 100
  local glance = tgt.glance
  local crit_w = max(0.0, min(s.mcrit - tgt.crit_sup / 100, 1 - miss - dodge - parry - glance))
  local hit_w = 1 - miss - dodge - parry - glance - crit_w
  local crit_y = max(0.0, min(s.mcrit - tgt.crit_sup / 100, 1 - miss - dodge - parry))
  local hit_y = 1 - miss - dodge - parry - crit_y
  local spell_hit = 1 - max(0.01, (tgt.spell_miss - hit - tal.spell_hit) / 100)
  local arm = 1 - T6.dr_armor(tgt.armor, T6.LEVEL)
  local speed = w.speed / (1 + s.haste / 100)
  local wdmg = w.dps * w.speed + s.ap / 14 * w.speed

  local rf_all, rf_holy = 0.0, 0.0
  if T6.RF_ON then rf_all, rf_holy = 0.80, 0.90 end
  local T_phys, T_holy = 1 + rf_all, 1 + rf_all + rf_holy
  local br, th = Py.od(), Py.od()
  local function add(name, dmg, mult)
    Py.set(br, name, Py.get(br, name, 0) + dmg)
    Py.set(th, name, Py.get(th, name, 0) + dmg * mult)
  end

  local r_ = blocks * tal.reckoning
  local extra = r_ / (1 + r_ * 1.5)
  local white_rate = 1 / speed + extra
  local land_w = 1 - miss - dodge - parry
  add("Auto-attack", white_rate * wdmg * (hit_w + 2 * crit_w + glance * tgt.glance_mult) * arm, T_phys)
  local S = T6.SEALS[seal]
  local seal_mult = 1 + tal.seal_mult
  local jc = iff(jotc, T6.JOTC, 0.0)
  local per = (S.swing * iff(S.speed_scaled, w.speed / 3.0, 1) + S.swing_coef * (sp + jc)) * seal_mult
  local hs_rate = iff(T6.HS_ON, 1 / (HS.cd - iff(tal.shieldsworn, 4, 0)), 0.0)
  local seal_dps = (white_rate * land_w + hs_rate * (1 - miss - dodge - parry)) * per
  add("Seal of " .. Py.capitalize(seal), seal_dps, T_holy)
  local hs_phys = HS.pct * wdmg * arm * (hit_y + 2 * crit_y)
  local hs_holy = (HS.flat + HS.coef * (sp + jc)) * (hit_y + 2 * crit_y)
  add("Holy Strike (weapon part)", hs_rate * hs_phys, T_phys + tal.iron_creed)
  add("Holy Strike (Holy part)", hs_rate * hs_holy, T_holy + tal.iron_creed)
  local hsd = (HSH.dmg + HSH.coef * (sp + jc)) * spell_hit * (1 + 0.5 * s.scrit)
  local hsd_add = (HSH.dmg + HSH.coef * sp) * spell_hit * (1 + 0.5 * s.scrit)
  if tal.holy_shield then
    add("Holy Shield", hs_blocks * hsd, T_holy + 0.20)
    if tal.shieldsworn then
      add("Holy Shield (from Holy Strike)", hs_rate * (1 - miss - dodge - parry) * hsd, T_holy + 0.20)
    end
  end
  local jrate = iff(T6.J_ON, 1 / tal.judge_cd + iff(tal.swift, 1 / 60, 0), 0.0)
  local j_land = 1 - miss - dodge
  local j_crit = max(0.0, min(s.mcrit - tgt.crit_sup / 100, j_land))
  local jd = (S.judge + S.judge_coef * (sp + jc)) * seal_mult * (j_land + j_crit)
  add("Judgement", jrate * jd, T_holy)
  local spend = (HSH.mana / HSH.cd + HS.mana * hs_rate + S.mana / 30) * tal.mana_instant
    + T6.JUDGE_MANA * jrate * tal.mana_instant - jrate * tal.sanct * 0.6 * S.mana
  local p_block_3s = 1 - math.exp(-blocks * 3)
  local ss_hs = iff(tal.shieldsworn, tal.shield_spec_mana * hs_rate * (1 - miss - dodge - parry) * 0.04 * s.mana, 0.0)
  local gain = tal.shield_spec_mana * p_block_3s * 0.04 * s.mana / 3 + ss_hs + s.mp5 / 5 + tal.reverence * (15 + s.spirit / 5) / 2
  local consec_cost = C.mana * tal.holy_cost * tal.mana_instant / C.cd
  if jotc then spend = spend + T6.JOTC_MANA * tal.mana_instant / fight end
  local budget = s.mana * T6.POOL_SCALE / fight + gain - spend
  local consec_frac
  if consec_cost <= 0 or C.dmg <= 0 then consec_frac = 0.0
  elseif force_consec then consec_frac = 1.0
  else consec_frac = max(0.0, min(1.0, budget / consec_cost)) end
  spend = spend + consec_cost * consec_frac
  local cd = (C.dmg + C.coef * sp) * spell_hit * (1 + tal.consec_ground) / C.cd * consec_frac * iff(T6.DOT_CRIT, 1 + 0.5 * s.scrit, 1)
  add("Consecration", cd * min(n, 4), T_holy)
  if seal == "fury" then dtps = dtps - min(dtps, S.absorb * seal_dps) end

  local bv, tv = {}, {}
  for _, v in Py.items(br) do bv[#bv + 1] = v end
  for _, v in Py.items(th) do tv[#tv + 1] = v end
  local dps, tps = psum(bv), psum(tv)
  local out = { consec_frac = consec_frac, mana_left = (s.mana * T6.POOL_SCALE + (gain - spend) * fight), dps = dps, tps = tps,
    dtps = dtps, ttl = s.hp / max(dtps, 1e-9), mana_net = gain - spend, crit_immune = tb.crit == 0, crush = tb.crush,
    table = tb, stats = s, hs_up = hs_up, redoubt_up = red_up }
  if scenario == "elite" and n > 1 then
    local add_t = (cd * T_holy) + iff(tal.holy_shield, hs_blocks * hsd_add * (T_holy + 0.20) / n, 0)
    out.tps_per_add = add_t
    out.tps_primary = tps - add_t * (n - 1)
  end
  if detail then out.breakdown = br; out.threat = th end
  return out
end

-- ---------------- level scaling (Python: apply_level; the originals are this file's level-60 values) ----------------
local function deep(t) if type(t) ~= "table" then return t end local o = {} for k, v in pairs(t) do o[k] = deep(v) end return o end
-- BASE_MANA comes from apply_level's first paladin table (Python: _ORIG, taken on the first call)
local O = { BASE = deep(T6.BASE), HOLY_STRIKE = deep(T6.HOLY_STRIKE), HOLY_SHIELD = deep(T6.HOLY_SHIELD), CONSEC = deep(T6.CONSEC),
  SEALS = deep(T6.SEALS), DEVOTION = T6.DEVOTION, TARGETS = deep(T6.TARGETS),
  JOTC = T6.JOTC, KINGS = T6.KINGS }
local function update(t, src) for k, v in pairs(src) do t[k] = v end end

-- pal: the Paladin's level-60 BASE_MANA, BASE_MELEE_CRIT, AGI_PER_CRIT, BASE_SPELL_CRIT and INT_PER_SCRIT, and its flat
-- BASE_DODGE (model tables)
function T6.apply_level(level, R, lin, pal)
  if O.BASE_MANA == nil then O.BASE_MANA = pal.BASE_MANA end
  T6.LEVEL = level
  T6.BASE_MELEE_CRIT, T6.AGI_PER_CRIT = pal.BASE_MELEE_CRIT, pal.AGI_PER_CRIT
  T6.BASE_SPELL_CRIT, T6.INT_PER_SCRIT = pal.BASE_SPELL_CRIT, pal.INT_PER_SCRIT
  T6.BASE_DODGE = pal.BASE_DODGE
  T6.STAMINA_HEALTH = pal.stamina_health
  for k_, t in pairs(T6.TARGETS) do
    for k in pairs(t) do t[k] = nil end
    update(t, O.TARGETS[k_])
  end
  local function p(n, m, talent) return R(n, m or "amt", "paladin", talent or false) end
  T6.HS_ON, T6.J_ON, T6.RF_ON = p("Holy Strike", "avail") > 0, p("Judgement", "avail") > 0, p("Righteous Fury", "avail") > 0
  for k, v in Py.items(O.BASE) do Py.set(T6.BASE, k, 20 + (v - 20) * (level - 1) / 59) end
  update(T6.HOLY_STRIKE, { flat = O.HOLY_STRIKE.flat * p("Holy Strike"), mana = O.HOLY_STRIKE.mana * p("Holy Strike", "cost") })
  update(T6.HOLY_SHIELD, { dmg = O.HOLY_SHIELD.dmg * p("Holy Shield", nil, true), mana = O.HOLY_SHIELD.mana * p("Holy Shield", "cost") })
  update(T6.CONSEC, { dmg = O.CONSEC.dmg * p("Consecration") * b2n(p("Consecration", "avail") > 0), mana = O.CONSEC.mana * p("Consecration", "cost") })
  local r_sor, r_sof = p("Seal of Righteousness", "cost"), p("Seal of Fury", "cost") * b2n(p("Seal of Fury", "avail") > 0)
  local d_sof = p("Seal of Fury") * b2n(p("Seal of Fury", "avail") > 0)   -- Seal of Fury's damage follows its rank's damage share
  local OS = O.SEALS
  update(T6.SEALS.righteousness, { swing = OS.righteousness.swing * r_sor, judge = OS.righteousness.judge * r_sor,
    mana = OS.righteousness.mana * r_sor })
  update(T6.SEALS.fury, { swing = OS.fury.swing * d_sof, judge = OS.fury.judge * d_sof, mana = OS.fury.mana * max(r_sof, 0.01) })
  T6.BASE_HP, T6.BASE_MANA = T6.BASE_HEALTH[level], O.BASE_MANA * lin()
  T6.DEVOTION = O.DEVOTION * p("Devotion Aura")
  T6.JUDGE_MANA = 0.06 * T6.BASE_MANA
  T6.JOTC_MANA = 160 * p("Seal of the Crusader", "cost")
  T6.JOTC = O.JOTC * p("Seal of the Crusader") * b2n(p("Seal of the Crusader", "avail") > 0)
  T6.KINGS = iff(p("Blessing of Kings", "avail") > 0, O.KINGS, 1.0)
  update(T6.TARGETS.boss, { level = level + 3, armor = 3731 * (level + 3) / 63, swing = 5000 * lin(1.5) })
  update(T6.TARGETS.elite, { level = level, armor = 3400 * level / 60, swing = 2000 * lin(1.5) })
  if T6.MODE ~= "chart" then update(T6.TARGETS.boss, T6.TARGETS.elite) end
end
