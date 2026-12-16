-- Forever Toolset model: Lua port of the shared part of site/calc/py/model.py.
-- It mirrors the Python function by function (same names, same operand order) so the two can be compared side by
-- side; tools/golden checks they give the same numbers. Python module globals are fields of M (M.LV, M.FIGHT, ...).
local _, ns = ...
local Py = ns.Py
local truthy, b2n, iff, psum, get = Py.truthy, Py.b, Py.iff, Py.sum, Py.get
local max, min, ceil = math.max, math.min, math.ceil
local D = ns.ModelData

local M = {}
ns.Model = M
M.FN = {}        -- class name -> model function (filled by the class files, wrapped by M.with_fight)
M.STATS = {}     -- class name -> stats step (filled by the class files; Python's STATS)

M.FIGHT = 120.0
M.RESHIFT = { false }   -- a Cat Form build that shifts out to cast: one Cat Form shift back per pull is charged
M.ST_FIGHT, M.AOE_FIGHT = 120.0, 30.0
M.SUSTAIN, M.SUSTAIN_WINDOW = false, 120.0

function M.pool_scale()
  if M.SUSTAIN and M.FIGHT < M.ST_FIGHT then return M.FIGHT / M.SUSTAIN_WINDOW end
  return 1.0
end

M.B, M.G = {}, {}       -- filled by the engine: B[key] = {class, talents}, G[key] = gear profile
M.RANKS = D.RANKS
M.LV = 60
M.CLS = { "warrior" }
M.TGT = {}
M.MODE = "elite"

function M.set_level(level)
  M.LV = level
  local LV = level
  local T = M.TGT
  for k in pairs(T) do T[k] = nil end
  T.boss = { miss = 9, dodge = 6.5, parry = 14, glance = 0.40, gm = 0.65, sup = 1.8, smiss = 17, armor = 3731 * (LV + 3) / 63, n = 1, skill_diff = 15, level = LV + 3 }
  T.aoe = { miss = 5, dodge = 5, parry = 5, glance = 0.10, gm = 0.95, sup = 0, smiss = 4, armor = 3400 * LV / 60, n = 4, skill_diff = 0, level = LV }
  T.elite1 = Py.copy(T.aoe, { n = 1 })
  if M.MODE ~= "chart" then T.boss = Py.copy(T.elite1) end
  M.INC1 = iff(M.MODE == "chart", 2500, 1000)
end

local function set(list) local s = {} for _, x in ipairs(list) do s[x] = true end return s end
M.TALENT_SPELLS = {}   -- class -> set of abilities a talent teaches (lists in tables.json)
for c, list in pairs(D.model.TALENT_SPELLS) do M.TALENT_SPELLS[c] = set(list) end
M.CUR_TAL = { {} }
M.TANK_DMG = {}
M.LEARN = D.LEARN

function M.K(spell, cls) return M.R(spell, "avail", cls) > 0 end

function M.has_talent_spell(spell, cls)
  local c = cls or M.CLS[1]
  local ts = M.TALENT_SPELLS[c]
  return not (ts and ts[spell]) or truthy(M.CUR_TAL[1][spell])
end

-- the highest rank in a list: by level, then amount (first one wins ties, like Python's max)
local function best_rank(rs)
  local b
  for _, r in ipairs(rs) do
    if not b or r[1] > b[1] or (r[1] == b[1] and (r[2] or 0) > (b[2] or 0)) then b = r end
  end
  return b
end

function M.R(spell, mode, cls, talent)
  mode = mode or "amt"
  if not M.has_talent_spell(spell, cls) then return 0.0 end
  local c = cls or M.CLS[1]
  local rows = (M.RANKS[c] or {})[spell]
  if not rows or #rows == 0 then
    local lv = (M.LEARN[c] or {})[spell]
    if lv ~= nil and lv > M.LV then return 0.0 end
    return 1.0
  end
  local known = {}
  for _, r in ipairs(rows) do if r[1] <= M.LV then known[#known + 1] = r end end
  if #known == 0 then
    if not talent then return 0.0 end
    known = { rows[1] }
  end
  if mode == "avail" then return 1.0 end
  local top, pick = best_rank(rows), best_rank(known)
  local i = iff(mode == "amt", 2, 3)
  if not truthy(top[i]) or not truthy(pick[i]) then return 1.0 end
  return pick[i] / top[i]
end

function M.lin(power) return (M.LV / 60.0) ^ (power or 1.0) end

M.set_level(60)
M.BASE = D.model.BASE
M.AGI_CRIT = D.model.AGI_CRIT
M.MELEE_BASE_CRIT = D.model.MELEE_BASE_CRIT
M.BASE_DODGE = D.model.BASE_DODGE
M.RAGE_TAKEN_ARMOR = D.model.RAGE_TAKEN_ARMOR   -- {attacker level, assumed armor reduction} for rage from hits taken
M.SPELL_CRIT = D.model.SPELL_CRIT
M.AMMO_DPS = D.model.AMMO_DPS
M.HP_PER_STAMINA = D.model.HP_PER_STAMINA   -- health per Stamina above 20 (Blizzard's Dec 1 hotfix: 15, was 10)
M.BASE_HEALTH = D.model.BASE_HEALTH   -- class -> base health at levels 1 to 60 (Classic's)

-- Health from Stamina: 1 for each of the first 20 points, HP_PER_STAMINA for each point above 20
function M.stamina_health(stamina)
  return min(stamina, 20) + M.HP_PER_STAMINA * max(0, stamina - 20)
end

-- Base health (before Stamina) of a class at a level (Python: BASE_HEALTH[cls][level - 1])
function M.base_health(cls, level)
  return M.BASE_HEALTH[cls][level]
end

function M.lp_alloc(items, budget, gcd_budget)
  gcd_budget = gcd_budget or 1.0
  local c, A1, A2, bnd = {}, {}, {}, {}
  for k, it in ipairs(items) do
    c[k] = -it.val; A1[k] = it.cost; A2[k] = it.gcd
    bnd[k] = { it.lo or 0.0, iff(it.cap == nil, false, it.cap) }
  end
  local res = ns.linprog(c, { A1, A2 }, { max(0.0, budget), gcd_budget }, bnd)
  local out = {}
  for k, it in ipairs(items) do out[it.name] = iff(res.success, res.x[k], 0.0) end
  return out
end

function M.cdfrac(cd)
  if M.FIGHT >= M.ST_FIGHT then return 1.0 end
  return min(1.0, M.FIGHT / cd)
end

function M.up(dur, cd)
  if M.FIGHT < M.ST_FIGHT and cd > M.FIGHT then return min(1.0, dur / cd) end
  return min(1.0, dur * ceil(M.FIGHT / cd) / M.FIGHT)
end

function M.rage_conversion(level)
  return 0.0091107836 * level * level + 3.225598133 * level + 4.2652911
end

-- The armor reduction the game assumes for rage from a melee hit taken from an attacker of this level (RAGE_TAKEN_ARMOR)
function M.rage_taken_armor(level)
  local rows = M.RAGE_TAKEN_ARMOR
  if level <= rows[1][1] then return rows[1][2] end
  for i = 2, #rows do
    if level <= rows[i][1] then
      local lo, hi = rows[i - 1], rows[i]
      return lo[2] + (hi[2] - lo[2]) * (level - lo[1]) / (hi[1] - lo[1])
    end
  end
  return rows[#rows][2]
end

-- Attack table of the mob t hitting a Warrior or Bear tank (one roll), as fractions
function M.tank_hits(t, defense, dodge, parry, block)
  local sd = t.skill_diff * 0.04
  local d = (defense - 5 * M.LV) * 0.04
  local order = { { "miss", 5 + d - sd }, { "dodge", dodge - sd }, { "parry", parry - sd }, { "block", block - sd },
    { "crit", max(0.0, 5 - d + sd) }, { "crush", iff(t.level - M.LV >= 3, 15.0, 0.0) } }
  local left, tb = 100.0, {}
  for _, kx in ipairs(order) do
    local x = max(0.0, min(kx[2], left)); tb[kx[1]] = x / 100; left = left - x
  end
  tb.hit = left / 100
  return tb
end

-- Rage per second a tank gains from the melee hits it takes (see model.py rage_taken)
function M.rage_taken(t, tname, tb, dmg_taken)
  dmg_taken = dmg_taken or 1.0
  local inc = iff(tname == "boss", M.INC1, 4 * 1000) * M.lin(1.5) * dmg_taken
  local out = tb.hit + tb.block + 2 * tb.crit + 1.5 * tb.crush
  return 2.5 * (1 - M.rage_taken_armor(t.level)) * inc * out / M.rage_conversion(t.level)
end

function M.armor_mult(t, ignore)
  local a = t.armor * (1 - (ignore or 0.0))
  return 1 - a / (a + 400 + 85 * M.LV)
end

-- ---------------- character ----------------
local STAT_KEYS = { "strength", "agility", "stamina", "intellect", "spirit", "attack_power", "ranged_attack_power",
  "feral_attack_power", "crit", "hit", "haste", "expertise", "spell_power", "spell_damage", "spell_healing", "fire_damage",
  "frost_damage", "shadow_damage", "nature_damage", "arcane_damage", "holy_damage", "mp5", "block", "weapon_dps", "ranged_dps",
  "dodge", "defense", "parry", "block_rating" }
local BASE_KEYS = { "strength", "agility", "stamina", "intellect", "spirit" }

function M.char(key, extra)
  local cls, tal = Py.capitalize(M.B[key][1]), M.B[key][2]
  M.CLS[1] = cls:lower()
  local g = M.G[key]
  local s = {}
  for _, k in ipairs(STAT_KEYS) do s[k] = 0.0 end
  for i, k in ipairs(BASE_KEYS) do
    local v = M.BASE[cls][i]
    s[k] = s[k] + (20 + (v - 20) * (M.LV - 1) / 59)
  end
  for k, v in pairs(g.stats) do if s[k] ~= nil then s[k] = s[k] + v end end
  for k, v in pairs(extra or {}) do s[k] = (s[k] or 0) + v end
  s.cls = cls; s.tal = tal; s.g = g
  return s
end

-- Intellect and spirit talents on char()'s stats, in place (T: M.Tget of the build's talents). Each intellect talent
-- belongs to one class, so one factor covers them all.
function M.talent_stat_mults(s, T)
  s.intellect = s.intellect * (1 + 0.02 * (T("Divine Intellect", 0) + T("Mental Strength", 0) + T("Ancestral Knowledge", 0)
    + T("Heart of the Wild", 0) + T("Arcane Mind", 0)))
  s.spirit = s.spirit * (1 + 0.05 * T("Living Spirit", 0))
end

-- The Druid's Mark of the Wild on itself, in place: +12 strength, agility, intellect and spirit at the top rank
-- (rank-scaled, learned at 1). druid_stats and Heal.stats call it before Heart of the Wild.
function M.mark_of_the_wild(s)
  for _, k_ in ipairs({ "strength", "agility", "intellect", "spirit" }) do s[k_] = s[k_] + 12 * M.R("Mark of the Wild", nil, "druid") end
end

-- tal.get: T(name) is nil when the talent isn't taken; T(name, 0) gives the default
function M.Tget(tal) return function(name, d) local v = tal[name] if v == nil then return d end return v end end

function M.spell_power(s, school)
  local sp = s.spell_power + s.spell_damage + s.spell_healing / 3
  if school then sp = sp + (s[school .. "_damage"] or 0) end
  return sp
end

-- Attack power from strength and agility by class, without forms (casters: strength - 10)
function M.attack_power(s)
  local cls = s.cls
  if cls == "Warrior" or cls == "Paladin" or cls == "Shaman" then return 3 * M.LV - 20 + 2 * s.strength + s.attack_power end
  if cls == "Rogue" or cls == "Hunter" then return 2 * M.LV - 20 + s.strength + s.agility + s.attack_power end
  if cls == "Druid" then return 2 * s.strength - 20 + s.attack_power end
  return s.strength - 10 + s.attack_power
end

-- Agility per 1% melee crit, and per 1% dodge: the class's level-60 value, falling with level (floor 0.2 x)
function M.agi_per_pct(cls)
  return (M.AGI_CRIT[cls] or 20) * max(0.2, M.LV / 60)
end

function M.melee_crit(s, bonus)
  local per = M.agi_per_pct(s.cls)
  return ((M.MELEE_BASE_CRIT[s.cls] or 0) + s.agility / per + s.crit + (bonus or 0.0)) / 100
end

function M.spell_crit(s, bonus)
  local sc = M.SPELL_CRIT[s.cls] or { 1.0, 60 }
  return (sc[1] + s.intellect / (sc[2] * max(0.2, M.LV / 60)) + s.crit + (bonus or 0.0)) / 100
end

-- ---------------- the stats step ----------------
-- Each class has a stats step next to its class code (warrior_stats ... druid_stats, paladin_stats over Ret60/Tank60's
-- char_stats, ns.Heal.stats for the healers): step(key, buffs, extra) -> s, v (buffs nil = true). s is the class's working
-- stats (char() plus its self-buffs and talents), v the values its formula reads and v.reads, the character sheet's rows
-- that formula reads. The class function reads s and v before its rotation; buffs false leaves out everything that needs
-- a buff, form, stance, aura, weapon imbue or target debuff (the Unbuffed column). M.stats(key, role) runs a step both ways.
function M.cat(a, b)
  local out = {}
  for _, x in ipairs(a) do out[#out + 1] = x end
  for _, x in ipairs(b) do out[#out + 1] = x end
  return out
end
M.MELEE_READS = { "strength", "agility", "ap", "mcrit", "hit", "haste", "weapon" }
M.CASTER_READS = { "intellect", "spirit", "sp", "scrit", "hit", "haste", "mp5", "mana" }
M.HEAL_READS = { "intellect", "spirit", "heal", "scrit", "haste", "mp5", "mana" }

-- One column of the character sheet: s's stats and v's values over the defaults below (the in-game formulas).
-- reads: the rows the model's formula reads (the others become false, Python's None); nil keeps every row.
function M.layer(cls, s, v, reads)
  local out = { strength = s.strength, agility = s.agility, stamina = s.stamina, intellect = s.intellect, spirit = s.spirit,
    hit = s.hit, haste = s.haste, mp5 = s.mp5, weapon = 1 }
  for k, x in pairs(v) do if k ~= "reads" then out[k] = x end end
  if out.ap == nil then out.ap = M.attack_power(s) end
  if out.sp == nil then out.sp = M.spell_power(s) end
  if out.heal == nil then out.heal = s.spell_healing + s.spell_power end
  if out.mcrit == nil and M.AGI_CRIT[cls] then out.mcrit = M.melee_crit(s) end
  if out.scrit == nil and M.SPELL_CRIT[cls] then out.scrit = M.spell_crit(s) end
  if out.mana == nil and M.BASE_MANA[cls] then out.mana = M.BASE_MANA[cls] * M.lin() + 15 * out.intellect end
  if out.armor == nil then out.armor = (s.g.stats.armor or 0) + 2 * s.agility end
  if out.feral_ap == nil and cls == "Druid" then out.feral_ap = s.feral_attack_power end
  if reads then
    local r = {}
    for _, k in ipairs(reads) do r[k] = true end
    for k in pairs(out) do if not r[k] then out[k] = false end end
  end
  return out
end

-- The stats step of one model, for the character sheet: {unbuffed, final}, two layers of sheet rows (see Python's stats()).
function M.stats(key, role)
  local cls = Py.capitalize(M.B[key][1])
  if role == "heal" then
    local H = ns.Heal
    local function lay(s, reads) return M.layer(cls, s, { heal = s.H, scrit = s.scrit, mana = s.mana }, reads) end
    return { unbuffed = lay(H.stats(key, false), nil), final = lay(H.stats(key), M.HEAL_READS) }
  end
  local step = M.STATS[cls]
  local extra = nil
  if cls == "Shaman" then extra = role == "tank" end
  local s0, v0 = step(key, false, extra)
  local s1, v1 = step(key, true, extra)
  return { unbuffed = M.layer(cls, s0, v0), final = M.layer(cls, s1, v1, v1.reads) }
end

-- Melee attack table (Python class Melee)
local Melee = {}
Melee.__index = Melee
M.Melee = Melee
function Melee.new(t, hit, exp, crit, dual, front)
  local self = setmetatable({}, Melee)
  self.miss_w = max(0, t.miss + iff(dual, 19, 0) - hit) / 100
  self.miss_y = max(0, t.miss - hit) / 100
  self.dodge = max(0, t.dodge - exp) / 100
  self.parry = iff(front, max(0, t.parry - exp) / 100, 0.0)
  self.glance, self.gm = t.glance, t.gm
  self.crit = max(0.0, crit - t.sup / 100)
  self.land_y = 1 - self.miss_y - self.dodge - self.parry
  self.land_w = 1 - self.miss_w - self.dodge - self.parry
  return self
end
function Melee:white(cm, crit)
  cm = cm or 2.0
  local c = iff(crit == nil, self.crit, crit ~= nil and max(0.0, crit))
  c = min(c, 1 - self.miss_w - self.dodge - self.parry - self.glance)
  local h = 1 - self.miss_w - self.dodge - self.parry - self.glance - c
  return h + self.glance * self.gm + c * cm, c
end
function Melee:yellow(cm, crit, cant_dodge)
  cm = cm or 2.0
  local c = iff(crit == nil, self.crit, crit ~= nil and max(0.0, crit))
  local land = self.land_y + iff(cant_dodge, self.dodge + self.parry, 0)
  return land * (1 + min(c, 1) * (cm - 1))
end

function M.spell_mult(t, hit, crit, cm)
  cm = cm or 1.5
  local p = 1 - max(0.01, (t.smiss - hit) / 100)
  return p * (1 + min(crit, 1) * (cm - 1)), p
end

-- The hit and expertise (in %) from gear past which this spec's damage against the elite gains nothing: see model.py's
-- gear_cap (the Gear Finder's cap-aware weights). A stat with no cap is left out.
function M.gear_cap(cls, key)
  local t = M.TGT.elite1
  local function T(n) return get(M.CUR_TAL[1], n, 0) end
  local melee, spell, dodge = t.miss, t.smiss - 1, t.dodge
  local hit, exp = 0, 0
  if cls == "Warrior" then
    hit, exp = melee, dodge
  elseif cls == "Rogue" then
    hit, exp = melee - T("Precision"), dodge - T("Weapon Expertise")
  elseif cls == "Hunter" then
    hit, exp = melee - T("Surefooted"), iff(key == "survival-hunter", dodge, 0)
  elseif cls == "Mage" then
    hit = spell - 2 * T("Precision")
  elseif cls == "Priest" then
    if key == "shadow-priest" then hit = spell - T("Shadow Focus") end
  elseif cls == "Warlock" then
    hit = spell - T("Suppression")
  elseif cls == "Shaman" then
    if key == "elemental-shaman" then hit = spell - T("Tidal Focus")
    elseif key == "enhancement-shaman" then hit, exp = melee, dodge end
  elseif cls == "Druid" then
    if key == "restoration-druid" then -- nothing
    elseif M.druid_caster(key) then hit = spell - 2 * T("Nature's Reach")
    else hit, exp = melee, dodge end
  elseif cls == "Paladin" then
    if key ~= "holy-paladin" then hit, exp = melee - T("Precision"), dodge end
  end
  local out = {}
  if hit > 0 then out.hit = hit end
  if exp > 0 then out.expertise = exp end
  return out
end

-- ---------------- casters: mana ----------------
M.COST = D.model.COST
M.BASE_MANA = D.model.BASE_MANA
M.REGEN = D.model.REGEN

function M.cost_mult(key, T, crit)
  crit = crit or 0.0
  local cls = M.B[key] and Py.capitalize(M.B[key][1]) or ""
  if cls == "Mage" then
    return (1 - 0.02 * T("Arcane Concentration", 0)) * (1 - 0.1 * T("Master of Elements", 0) * crit)
      * iff(key == "frost-mage", 1 - 0.05 * T("Frost Channeling", 0), 1) * (1 + 0.30 * M.up(15, 180) * b2n(T("Arcane Power")))
  end
  if cls == "Priest" then
    return iff(key == "shadow-priest" and truthy(T("Shadowform")), 0.5, 1.0)   -- Mental Agility is on each spell's own cost, in priest()
  end
  if cls == "Warlock" then return 1 - 0.025 * T("Cataclysm", 0) end
  if cls == "Shaman" then return (1 - 0.02 * T("Convection", 0)) * iff(truthy(T("Elemental Focus")), 0.9, 1.0) end
  if cls == "Druid" then return (1 - 0.0833 * T("Moonglow", 0)) * (1 - 0.006 * T("Starlight Wrath", 0)) * iff(M.LV >= 20, 0.95, 1.0) end
  return 1.0
end

function M.mana_gem()
  for _, g in ipairs({ { "Ruby", 1100 }, { "Citrine", 850 }, { "Jade", 600 }, { "Agate", 400 } }) do
    if M.K("Conjure Mana " .. g[1], "mage") then return g[2] end
  end
  return 0.0
end

local function regen_frac(cls, T, hunter)
  if cls == "Mage" then return 0.5 + T("Arcane Meditation", 0) / 6 end
  if cls == "Priest" then return T("Meditation", 0) / 6 end
  if cls == "Druid" then return T("Reflection", 0) / 6 end
  if cls == "Shaman" then return T("Mindfulness", 0) / 6 + iff(truthy(T("Improved Stormstrike")), 0.5, 0) end
  if hunter and cls == "Hunter" then
    return 0.5 * T("Resourcefulness", 0) / 2 + (0.5 * T("Rapid Recuperation", 0) / 2 * iff(T("Rapid Killing") == 2, 2, 1))
  end
  return 0.0
end

-- Mana from one Mana Tide Totem (talent): 4 ticks of 110 / 166.25 / 246.25 / 362.5 by rank (Wowhead Forever's 88 / 133 /
-- 197 / 290, +25% in Blizzard's Dec 15 hotfix)
function M.mana_tide(T)
  return 362.5 * 4 * M.R("Mana Tide Totem", nil, "shaman", true) * b2n(T("Mana Tide Totem"))
end

function M.mana_limit(key, s, dps, mps, haste, extra_time)
  local cls, T = s.cls, M.Tget(s.tal)
  local base, rg = M.BASE_MANA[cls] * M.lin(), M.REGEN[cls]
  local pool = (base + 15 * s.intellect) * M.pool_scale()
  local tick = (rg[1] + s.spirit / rg[2]) / 2
  local frac = min(1.0, regen_frac(cls, T, false))
  local FIGHT = M.FIGHT
  local avail = pool + (s.mp5 / 5 + tick * frac) * FIGHT
  local need = mps * FIGHT
  local lost = 0.0
  if cls == "Mage" and need > avail then
    avail = avail + M.mana_gem() * M.cdfrac(120)
    if need > avail and M.K("Evocation", "mage") then
      avail = avail + tick * 16 * 8 * M.cdfrac(480); lost = lost + 8 * M.cdfrac(480)
    end
  end
  if cls == "Druid" and M.K("Innervate", "druid") then avail = avail + tick * (5 - frac) * 20 * M.cdfrac(360) end
  if cls == "Shaman" then
    avail = avail + (M.mana_tide(T) * M.cdfrac(300) + 0.02 * pool * FIGHT / 6 * b2n(T("Water Shield")))
  end
  if cls == "Warlock" and need > avail and M.K("Life Tap", "warlock") then
    local tap = (430 + s.spirit) * (1 + 0.1 * T("Improved Life Tap", 0))
    local taps = (need - avail) / tap
    lost = taps * max(1.0, 1.5 / haste)
    return dps * max(0.0, 1 - lost / FIGHT), string.format("Life Tap %.0fx", taps)
  end
  if need <= avail then return dps * (1 - lost / FIGHT), "mana ok" end
  local f = avail / need
  local wand = 0.0
  local w = s.g.wand or {}
  if truthy(w.dps) then wand = w.dps * (1 + 0.125 * T("Wand Specialization", 0)) * 0.9 end
  local act = (FIGHT - lost) / FIGHT
  return act * (f * dps + (1 - f) * wand), string.format("mana for %.0f%% of the fight", f * 100)
end

function M.mana_budget(key, s, haste)
  local cls, T = s.cls, M.Tget(s.tal)
  local base, rg = M.BASE_MANA[cls] * M.lin(), M.REGEN[cls]
  local pool = (base + 15 * s.intellect) * M.pool_scale()
  local tick = (rg[1] + s.spirit / rg[2]) / 2
  local frac = min(1.0, regen_frac(cls, T, true))
  local FIGHT = M.FIGHT
  local avail = pool + (s.mp5 / 5 + tick * frac) * FIGHT
  local acts = {}      -- {name, mana gained per use, seconds per use, max uses per second, health spent per use}
  local hp_budget = nil
  if cls == "Mage" then
    avail = avail + M.mana_gem() * M.cdfrac(120)
    if M.K("Evocation", "mage") then acts[#acts + 1] = { "Evocation", tick * 16 * 8, 8.0, M.cdfrac(480) / FIGHT, 0.0 } end
  end
  if cls == "Druid" and M.K("Innervate", "druid") then avail = avail + tick * (5 - frac) * 20 * M.cdfrac(360) end
  if cls == "Shaman" then
    avail = avail + (M.mana_tide(T) * M.cdfrac(300) + 0.02 * pool * FIGHT / 6 * b2n(T("Water Shield")))
  end
  if cls == "Warlock" then
    local hp = M.base_health("Warlock", M.LV) + M.stamina_health(s.stamina)
    hp_budget = (0.9 * hp * M.pool_scale() + 15 / 5 * FIGHT) / FIGHT
    if M.K("Life Tap", "warlock") then
      acts[#acts + 1] = { "Life Tap", (430 * M.R("Life Tap", nil, "warlock") + s.spirit) * (1 + 0.1 * T("Improved Life Tap", 0)),
        max(1.0, 1.5 / haste), 10.0, 430 + s.spirit }
    end
  end
  local wand = 0.0
  local w = s.g.wand or {}
  if truthy(w.dps) and (cls == "Mage" or cls == "Priest" or cls == "Warlock") then
    wand = w.dps * (1 + 0.125 * T("Wand Specialization", 0)) * 0.9
  end
  if cls == "Shaman" or cls == "Druid" then
    local mh = s.g.mh
    local ap = iff(cls == "Shaman", 3 * M.LV - 20 + 2 * s.strength, 2 * s.strength - 20)
    wand = (mh.dps + ap / 14) * M.armor_mult(M.TGT.boss) * 0.75 * (1 + M.melee_crit(s))
  end
  return avail / FIGHT, acts, wand, hp_budget
end

function M.spell_base(name)
  for _, sep in ipairs({ " (", " x", " cycle", " +" }) do
    if Py.contains(name, sep) then name = Py.split0(name, sep) end
  end
  return name
end

function M.cost_r(name)
  local c = M.R(M.spell_base(name), "cost")
  if c > 0 then return c end
  local a = M.R(M.spell_base(name), "avail")
  if truthy(a) then return a end
  return 1.0
end

function M.lv_cost(parts)      -- {{spell, level-60 cost, casts}, ...}
  local xs = {}
  for i, p in ipairs(parts) do xs[i] = p[2] * p[3] * M.cost_r(p[1]) end
  return psum(xs)
end

function M.mk(name, mode, dmg, ct, kw)
  local d = { name = name, mode = mode, dmg = dmg, ct = ct }
  for k, v in pairs(kw or {}) do d[k] = v end
  return d
end

local function entry_cost(e)
  if e.cost ~= nil then return e.cost end
  return M.COST[e.name] or M.COST[M.spell_base(e.name)] or 0
end

function M.downranks(e, cls, spell, base, coef_sp, mult, level)
  local rows = {}
  for _, r in ipairs((D.RANKCAST[cls] or {})[spell] or {}) do
    if r[1] <= level and truthy(r[4]) then rows[#rows + 1] = r end
  end
  if #rows < 2 then return {} end
  local function best(rs)
    local b
    for _, r in ipairs(rs) do if not b or r[1] > b[1] or (r[1] == b[1] and r[2] > b[2]) then b = r end end
    return b
  end
  local top = best(rows)
  local full = best(D.RANKCAST[cls][spell])
  local out = {}
  for i, r in ipairs(Py.sorted(rows, function(a, b) return a[1] < b[1] end)) do
    if r ~= top then
      local ct = max(1.0, e.ct - (top[4] - r[4]))
      local pen = min(1.0, max(0.0, 1 - max(0, level - 17 - r[1]) * 0.05))
      local dmg = (base * r[2] / full[2] + coef_sp * min(1.0, r[4] / top[4]) * pen) * mult
      local kw = { cost_lv = e.cost_lv * r[3] / top[3], always = e.always or false }
      for _, k in ipairs({ "cd", "dur", "rate" }) do if e[k] ~= nil then kw[k] = e[k] end end
      out[#out + 1] = M.mk(spell .. " (rank " .. i .. ")", e.mode, dmg, ct, kw)
    end
  end
  return out
end

-- Best damage per second within both time and mana (a small linear program). Returns dps, ordered share.
function M.rot_mana(key, s, entries, haste, cmult, extra_mps, gcd)
  cmult, extra_mps, gcd = cmult or 1.0, extra_mps or 0.0, gcd or 1.5
  local budget, acts, wand, hp_budget = M.mana_budget(key, s, haste)
  budget = budget - extra_mps
  local names, d, tm, mn, ub, hl, lo_ = {}, {}, {}, {}, {}, {}, {}
  local extra_ = {}
  for _, e in ipairs(entries) do
    if e.dr then
      if e.cost_lv == nil then e.cost_lv = entry_cost(e) * M.cost_r(e.name) end
      for _, x in ipairs(M.downranks(e, unpack(e.dr))) do extra_[#extra_ + 1] = x end
    end
  end
  local all = Py.concat(entries, extra_)
  for _, e in ipairs(all) do
    local t
    if not truthy(e.fixed_ct) then t = max(max(e.ct, gcd) / haste, 1.0) else t = e.ct end
    local cap
    if e.mode == "dot" then cap = 1 / e.dur elseif e.mode == "cd" then cap = 1 / e.cd elseif e.mode == "rate" then cap = e.rate end
    if e.mode == "dot" and M.FIGHT < M.ST_FIGHT then
      local k_ = M.FIGHT / e.dur
      e = Py.copy(e, { dmg = e.dmg * k_ / ceil(k_ - 1e-9) })
    end
    names[#names + 1] = e.name
    d[#d + 1] = e.dmg * iff(truthy(M.R(M.spell_base(e.name), "avail")) or truthy(e.always), 1, 0)
    tm[#tm + 1] = t
    local lv_cost = e.cost_lv
    if lv_cost == nil then lv_cost = entry_cost(e) * M.cost_r(e.name) end
    mn[#mn + 1] = lv_cost * cmult
    ub[#ub + 1] = iff(cap == nil, false, cap)
    lo_[#lo_ + 1] = iff(cap ~= nil, min(e.lo or 0.0, cap or 0), e.lo or 0.0)
    hl[#hl + 1] = -(e.heal or 0.0)
  end
  for _, a in ipairs(acts) do
    names[#names + 1] = a[1]; d[#d + 1] = 0.0; tm[#tm + 1] = a[3]; mn[#mn + 1] = -a[2]; ub[#ub + 1] = a[4]; hl[#hl + 1] = a[5]; lo_[#lo_ + 1] = 0.0
  end
  if truthy(wand) then
    names[#names + 1] = iff(s.cls == "Mage" or s.cls == "Priest" or s.cls == "Warlock", "Wand", "Melee (out of mana)")
    d[#d + 1] = wand; tm[#tm + 1] = 1.0; mn[#mn + 1] = 0.0; ub[#ub + 1] = false; hl[#hl + 1] = 0.0; lo_[#lo_ + 1] = 0.0
  end
  local A, bnd = { tm, mn }, { 1.0, max(budget, 0.0) }
  -- shared cooldowns (e.g. Fire Blast inside a cycle and on its own): sum(uses x rate) <= 1 / cooldown
  local caps = Py.od()
  for _, e in ipairs(all) do for tag, c in pairs(e.grp_cap or {}) do Py.set(caps, tag, c) end end
  for tag, cap_ in Py.items(caps) do
    local row = {}
    for i, e in ipairs(all) do row[i] = (e.grp or {})[tag] or 0.0 end
    for i = #all + 1, #names do row[i] = 0.0 end
    A[#A + 1] = row; bnd[#bnd + 1] = cap_
  end
  local anylo = false
  for _, l in ipairs(lo_) do if l ~= 0 then anylo = true end end
  if anylo then
    local st, sm, sh = {}, {}, {}
    for i = 1, #lo_ do st[i] = lo_[i] * tm[i]; sm[i] = lo_[i] * mn[i]; sh[i] = lo_[i] * hl[i] end
    if psum(st) > 1.0 + 1e-9 or psum(sm) > max(budget, 0.0) + 1e-9 or (hp_budget ~= nil and psum(sh) > hp_budget + 1e-9) then
      return -1.0, Py.od()
    end
  end
  if hp_budget ~= nil then A[#A + 1] = hl; bnd[#bnd + 1] = hp_budget end
  local c, bounds = {}, {}
  for i = 1, #d do c[i] = -d[i]; bounds[i] = { lo_[i], ub[i] } end
  local res = ns.linprog(c, A, bnd, bounds)
  local x = res.x
  local share = Py.od()
  for i, nm in ipairs(names) do
    if x[i] > 1e-9 and d[i] > 0 then Py.set(share, nm, x[i] * d[i]) end
  end
  return -res.fun, share
end

M.DRUID_FF, M.WL_COE, M.ROGUE_EA_OPTION, M.WAR_SUNDER_OPTION = true, true, true, true
M.FIRE_MB_PROCS, M.FIRE_AB_OPTION, M.NOVA_SHATTER = 1, true, true      -- FIRE_MB_PROCS is multiplied (True == 1)

function M.show_gain(br, total, gain, label)
  local k = iff(total > 0, (total - gain) / total, 1.0)
  local out = Py.od()
  for nm, v in Py.items(br) do if type(v) == "number" then Py.set(out, nm, v * k) end end
  Py.set(out, label, gain)
  return out
end

-- ---------------- fight length by scenario (Python: _with_fight) ----------------
local function fight_for(tname)
  if tname == "aoe" or tname == "elite1" then return M.AOE_FIGHT end
  return M.ST_FIGHT
end
function M.with_fight(fn)
  return function(key, tname, ...)
    local sus = type(tname) == "string" and tname:sub(-4) == "_sus"
    if sus then tname = tname:sub(1, -5) end
    local old, old_s = M.FIGHT, M.SUSTAIN
    M.FIGHT = fight_for(tname)
    M.SUSTAIN = sus or old_s
    local ok, a, b = pcall(fn, key, tname, ...)
    M.FIGHT, M.SUSTAIN = old, old_s
    if not ok then error(a, 0) end
    return a, b
  end
end
