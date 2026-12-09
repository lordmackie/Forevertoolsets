-- Forever Toolset model: Paladin (port of paladin() and paladin_tps() in site/calc/py/model.py).
-- Paladins use the detailed models in Model/Ret60.lua and Model/Tank60.lua, rescaled to the level on every call.
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R6, T6 = ns.Ret60, ns.Tank60

-- The Paladin's level-60 base mana and crit constants, its base dodge and the stamina_health helper from the model,
-- for Ret60/Tank60.apply_level
function M.paladin_consts()
  return { BASE_MANA = M.BASE_MANA.Paladin, BASE_MELEE_CRIT = M.MELEE_BASE_CRIT.Paladin, AGI_PER_CRIT = M.AGI_CRIT.Paladin,
    BASE_SPELL_CRIT = M.SPELL_CRIT.Paladin[1], INT_PER_SCRIT = M.SPELL_CRIT.Paladin[2],
    BASE_DODGE = M.BASE_DODGE.Paladin, stamina_health = M.stamina_health }
end

local function prep_tank()
  T6.POOL_SCALE = M.pool_scale()
  T6.DOT_CRIT = true
  M.CLS[1] = "paladin"
  T6.MODE = M.MODE
  T6.apply_level(M.LV, M.R, M.lin, M.paladin_consts())
end

M.PALADIN_READS = { "strength", "agility", "intellect", "spirit", "ap", "sp", "mcrit", "scrit", "hit", "haste", "mp5", "mana", "weapon" }
M.TANK60_ROWS = { "hp", "defense", "dodge", "parry", "block", "block_value" }

-- The Paladin's stats step (see M.stats and Python's paladin_stats): Ret60.char_stats (Retribution and the Holy damage
-- rotation: Blessing of Might) and Tank60.char_stats (Protection: Blessing of Kings, Devotion Aura, and its defense
-- against a mob of your level)
local function paladin_stats(key, buffs)
  if buffs == nil then buffs = true end
  M.CLS[1] = "paladin"
  R6.MODE = M.MODE; T6.MODE = M.MODE
  local pal = M.paladin_consts()
  local g = M.G[key]; local tal = M.B[key][2]
  local stats = Py.copy(g.stats)
  stats.weapon_dps = nil
  if key == "protection-paladin" then
    T6.apply_level(M.LV, M.R, M.lin, pal)
    local te = T6.talents_effects(tal)
    local s = T6.char_stats(stats, te, buffs)
    local tb = T6.defense_table(s, te, T6.TARGETS.elite, 0.0, 0.0)
    return s, { ap = s.ap, sp = s.sp, mcrit = s.mcrit, scrit = s.scrit, hit = s.hit + te.hit, mana = s.mana,
      armor = s.armor_total, hp = s.hp, defense = s.defense_skill, dodge = tb.dodge * 100, parry = tb.parry * 100,
      block = tb.block * 100, block_value = s.block_value,
      reads = M.cat(M.cat(M.PALADIN_READS, { "stamina", "armor" }), M.TANK60_ROWS) }
  end
  R6.apply_level(M.LV, M.R, M.lin, pal)
  local te = R6.talents_effects(tal)
  stats.weapon_dps = g.mh.dps
  local s = R6.char_stats(stats, te, iff(buffs, "might", "none"))
  return s, { ap = s.ap, sp = s.sp, mcrit = s.mcrit, scrit = s.scrit, hit = s.hit + te.hit, mana = s.mana,
    armor = s.armor + 2 * s.agility, reads = M.PALADIN_READS }
end

local function paladin(key, tname)
  R6.POOL_SCALE = M.pool_scale(); T6.POOL_SCALE = R6.POOL_SCALE
  R6.DOT_CRIT = true; T6.DOT_CRIT = true
  M.CLS[1] = "paladin"
  R6.MODE = M.MODE; T6.MODE = M.MODE
  local pal = M.paladin_consts()
  R6.apply_level(M.LV, M.R, M.lin, pal); T6.apply_level(M.LV, M.R, M.lin, pal)
  local g = M.G[key]; local tal = M.B[key][2]
  local stats = Py.copy(g.stats)
  stats.weapon_dps = nil
  local tseal = iff(M.K("Seal of Fury"), "fury", "righteousness")
  local jc_ok = M.K("Seal of the Crusader")
  if key == "protection-paladin" then
    local te = T6.talents_effects(tal)
    local w = { speed = g.mh.speed, dps = g.mh.dps }
    if M.MODE ~= "chart" then
      -- calculator: the tank's damage is that of its threat rotation (the seal and Crusader choice with the most threat)
      local best_ = nil
      for _, seal in ipairs({ tseal }) do
        for _, jc in ipairs(iff(jc_ok, { false, true }, { false })) do
          local a
          if tname == "boss" then a = T6.tank(stats, w, te, seal, M.FIGHT, nil, nil, true, false, jc)
          else a = T6.tank(stats, w, te, seal, M.FIGHT, "elite", iff(tname == "aoe", 4, 1), true, false, jc) end
          if best_ == nil or a.tps > best_.tps then best_ = a end
        end
      end
      return best_.dps, Py.od(best_.breakdown)
    end
    if tname == "boss" then
      local a = T6.tank(stats, w, te, tseal, M.FIGHT, nil, nil, true, false, jc_ok)
      return a.dps, Py.od(a.breakdown)
    end
    local a = T6.tank(stats, w, te, tseal, M.FIGHT, "elite", 4, true)
    return a.dps, Py.od(a.breakdown)
  end
  local te = R6.talents_effects(tal)
  stats.weapon_dps = g.mh.dps
  local target = iff(tname == "boss", "boss", "elite")
  local best, bd = 0, Py.od()
  local seals = iff(te.soc, { "command", "righteousness" }, { "righteousness" })
  for _, seal in ipairs(seals) do
    for _, twist in ipairs({ false, true }) do
      local rot = { seal = seal, twist = twist, jotc = jc_ok, consecration = M.K("Consecration"), n = iff(tname == "boss", 1, 4) }
      local d, br = R6.dps(stats, g.mh.speed, te, rot, M.FIGHT, nil, true, target)
      if d > best then best, bd = d, Py.od(br) end
    end
  end
  if key == "holy-paladin" then
    local s = R6.char_stats(Py.copy(stats), te)
    local T_ = R6.TARGETS[target]
    local hit = 1 - math.max(0.01, (T_.spell_miss - s.hit - te.spell_hit) / 100)
    local cg = 0.05 * Py.get(tal, "Consecrated Ground", 0)
    local shock = (348 * M.R("Holy Shock", nil, nil, true) + 0.428 * (s.sp + R6.JOTC_BONUS)) * b2n(tal["Holy Shock"]) * hit
      * (1 + 0.5 * s.scrit) * (1 + cg) / 10
    if truthy(shock) then Py.set(bd, "Holy Shock", shock) end
    if truthy(cg) then Py.set(bd, "Consecrated Ground", best * cg * 0.3) end
    best = best + (shock + (best * cg * 0.3))
  end
  return best, bd
end

-- Prot Paladin threat: the tank model's threat, with the seal (and Judgement of the Crusader) that gives the most.
-- Returns tps, threat breakdown (Python returns them as one tuple); files the damage in M.TANK_DMG[tname].
local function paladin_tps(_, tname)
  prep_tank()
  local key = "protection-paladin"; local g = M.G[key]; local tal = M.B[key][2]
  local stats = Py.copy(g.stats); stats.weapon_dps = nil
  local te = T6.talents_effects(tal)
  local w = { speed = g.mh.speed, dps = g.mh.dps }
  local best = nil
  local seals = {}
  for _, x in ipairs(T6.SEAL_ORDER) do if M.K("Seal of " .. Py.capitalize(x), "paladin") then seals[#seals + 1] = x end end
  local has_fury = false             -- tanks use Seal of Fury once learned (its Judgement taunts)
  for _, x in ipairs(seals) do if x == "fury" then has_fury = true end end
  if has_fury then seals = { "fury" } end
  for _, seal in ipairs(seals) do
    for _, jotc in ipairs(iff(M.K("Seal of the Crusader", "paladin"), { false, true }, { false })) do
      local a
      if tname == "boss" then a = T6.tank(stats, w, te, seal, M.FIGHT, nil, nil, true, false, jotc)
      else a = T6.tank(stats, w, te, seal, M.FIGHT, "elite", iff(tname == "aoe", 4, 1), true, false, jotc) end
      if best == nil or a.tps > best[1] then
        local th = Py.od(a.threat)
        Py.set(th, "seal", seal .. iff(jotc, " + Judgement of the Crusader", ""))
        best = { a.tps, th }
        M.TANK_DMG[tname] = { a.dps, Py.od(a.breakdown) }
      end
    end
  end
  return best[1], best[2]
end

M.paladin = M.with_fight(paladin)
M.FN.Paladin = M.paladin
M.STATS.Paladin = paladin_stats
local tps_ = M.with_fight(paladin_tps)
function M.paladin_tps(tname) return tps_(nil, tname) end
