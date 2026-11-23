-- Forever Toolset model: Lua port of site/calc/py/engine.py (the Build Calculator's entry point).
-- calculate(payload) takes the same payload as the site ({cls, role, talents, gear}) and returns the same result table.
-- Classes are ported one at a time; a class (or role) not ported yet returns res.unported.
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, iff, psum = Py.truthy, Py.iff, Py.sum
local E = {}
ns.Engine = E

local function spec(key, label, kind) return { key, label, kind } end
E.SPECS = {
  Warrior = { spec("arms-warrior", "Battle Stance (Overpower, Mortal Strike, Slam)", "dps"),
    spec("fury-warrior", "Berserker Stance (Bloodthirst, Whirlwind)", "dps"),
    spec("protection-warrior", "Defensive Stance (Shield Slam, Revenge)", "tank") },
  Paladin = { spec("retribution-paladin", "Seals, Judgement, Holy Strike, Consecration", "dps"),
    spec("holy-paladin", "Seals, Judgement, Holy Shock", "dps"),
    spec("protection-paladin", "Righteous Fury, Holy Shield, Holy Strike", "tank") },
  Hunter = { spec("beast-mastery-hunter", "Ranged: Auto Shot, Aimed and Arcane Shot, pet", "dps"),
    spec("survival-hunter", "Melee: Raptor Strike, Mongoose Bite, pet", "dps") },
  Rogue = { spec("combat-rogue", "Builders, Slice and Dice, Eviscerate", "dps") },
  Priest = { spec("shadow-priest", "Shadow: Shadow Word: Pain, Mind Blast, Mind Flay", "dps"),
    spec("holy-priest", "Holy: Holy Fire, Smite", "dps") },
  Shaman = { spec("elemental-shaman", "Caster: Lightning Bolt, shocks, totems", "dps"),
    spec("enhancement-shaman", "Melee: Windfury, Stormstrike, totems", "dps") },
  Mage = { spec("fire-mage", "Fire: Fireball, Fire Blast, Pyroblast", "dps"),
    spec("frost-mage", "Frost: Frostbolt, Ice Lance", "dps"),
    spec("arcane-mage", "Arcane: Arcane Blast, Arcane Missiles", "dps") },
  Warlock = { spec("affliction-warlock", "Affliction: DoTs, Wrack or Shadow Bolt", "dps"),
    spec("demonology-warlock", "Demonology: DoTs, Searing Pain, Shadow Bolt", "dps"),
    spec("destruction-warlock", "Destruction: Immolate, Conflagrate, Incinerate", "dps") },
  Druid = { spec("balance-druid", "Caster: Moonfire, Starfire or Wrath", "dps"),
    spec("feral-dps-druid", "Cat Form: Shred or Claw, Rake, Rip", "dps"),
    spec("feral-tank-druid", "Bear Form: Maul, Lacerate, Swipe", "tank") },
}
E.TANK = { Warrior = "protection-warrior", Paladin = "protection-paladin", Druid = "feral-tank-druid", Shaman = "enhancement-shaman" }
E.HEALER = { Paladin = { "holy-paladin" }, Priest = { "holy-priest", "discipline-priest" }, Shaman = { "restoration-shaman" },
  Druid = { "restoration-druid" } }

function E.level_for(points) return math.min(60, 9 + math.max(0, points)) end

function E.gear_profile(items, level)
  local st = {}
  local g = { mh = nil, oh = nil, ranged = nil, wand = nil, shield = false }
  for _, it in ipairs(items) do
    for k, v in pairs(it.stats or {}) do st[k] = (st[k] or 0.0) + v end
    local sl, eq, ty = it.slot, it.equip or "", it.type or ""
    local spd = it.speed or 0
    if not truthy(spd) then spd = 2.0 end
    local dps = (it.stats or {}).weapon_dps or 0
    local rdps = (it.stats or {}).ranged_dps or 0
    if sl == "Main Hand" then
      g.mh = { dps = dps, speed = spd, twohand = (eq == "Two-Hand"), type = ty }
    elseif sl == "Off Hand" then
      if eq == "Off Hand (Shield)" then g.shield = true
      elseif eq == "One-Hand" or eq == "Off Hand (Weapon)" or eq == "Main Hand" then g.oh = { dps = dps, speed = spd, type = ty, twohand = false } end
    elseif sl == "Ranged" then
      if ty == "Wand" then g.wand = { dps = iff(truthy(rdps), rdps, dps), speed = spd }
      elseif ty == "Bow" or ty == "Gun" or ty == "Crossbow" or ty == "Thrown" then
        g.ranged = { dps = iff(truthy(rdps), rdps, dps), speed = spd, type = ty }
      end
    end
  end
  st.weapon_dps = nil; st.ranged_dps = nil
  if g.mh == nil then g.mh = { dps = 1.0 + level * 0.05, speed = 2.0, twohand = false, type = "Fist Weapon" } end
  if g.mh.twohand then g.oh = nil; g.shield = false end
  return { stats = st, mh = g.mh, oh = g.oh, ranged = g.ranged, wand = g.wand, shield = g.shield }
end

function E.sheet(cls, talents, prof, level)
  local key = E.SPECS[cls][1][1]
  M.B[key] = { cls:lower(), talents }; M.G[key] = prof
  local s = M.char(key)
  local T = M.Tget(talents)
  for _, t_ in ipairs({ "Divine Intellect", "Mental Strength", "Ancestral Knowledge", "Heart of the Wild", "Arcane Mind" }) do
    if truthy(T(t_)) then s.intellect = s.intellect * (1 + 0.02 * T(t_)) end
  end
  if truthy(T("Living Spirit")) then s.spirit = s.spirit * (1 + 0.05 * T("Living Spirit")) end
  local base_mana = { Mage = 1213, Priest = 1436, Warlock = 1093, Druid = 1244, Shaman = 1240, Hunter = 1342, Paladin = 1512 }
  local ap
  if cls == "Warrior" or cls == "Paladin" or cls == "Shaman" then ap = 3 * level - 20 + 2 * s.strength
  elseif cls == "Rogue" or cls == "Hunter" then ap = 2 * level - 20 + s.strength + s.agility
  elseif cls == "Druid" then ap = 2 * s.strength - 20
  else ap = s.strength end
  ap = ap + s.attack_power
  local rap = nil
  if cls == "Hunter" then rap = 2 * level - 10 + 2 * s.agility + s.ranged_attack_power + s.attack_power end
  local mc = M.AGI_CRIT[cls] and M.melee_crit(s) or nil
  if cls == "Paladin" then mc = (0.65 + s.agility / (20 * math.max(0.2, level / 60)) + s.crit) / 100 end
  local sc
  if M.SPELL_CRIT[cls] then sc = M.spell_crit(s)
  elseif cls == "Paladin" then sc = (3.3 + s.intellect / (54 * math.max(0.2, level / 60)) + s.crit) / 100 end
  local out = { { "Level", level }, { "Strength", s.strength }, { "Agility", s.agility }, { "Stamina", s.stamina },
    { "Intellect", s.intellect }, { "Spirit", s.spirit }, { "Attack power", ap } }
  if rap ~= nil then out[#out + 1] = { "Ranged attack power", rap } end
  if cls == "Druid" and truthy(s.feral_attack_power) then out[#out + 1] = { "Feral attack power (forms)", s.feral_attack_power } end
  out[#out + 1] = { "Spell power", M.spell_power(s) }
  out[#out + 1] = { "Healing power", s.spell_healing + s.spell_power }
  if mc ~= nil then out[#out + 1] = { "Melee crit", string.format("%.1f%%", mc * 100) } end
  if sc ~= nil then out[#out + 1] = { "Spell crit", string.format("%.1f%%", sc * 100) } end
  out[#out + 1] = { "Hit", string.format("%g%%", s.hit) }
  out[#out + 1] = { "Haste", string.format("%g%%", s.haste) }
  out[#out + 1] = { "MP5", s.mp5 }
  if base_mana[cls] then out[#out + 1] = { "Mana", base_mana[cls] * M.lin() + 15 * s.intellect } end
  out[#out + 1] = { "Armor", (prof.stats.armor or 0) + 2 * s.agility }
  if prof.mh then out[#out + 1] = { "Main hand", string.format("%.1f DPS, %.1f s", prof.mh.dps, prof.mh.speed) } end
  for _, kv in ipairs(out) do
    if type(kv[2]) == "number" and kv[1] ~= "Level" then kv[2] = Py.round1(kv[2]) end
  end
  return out
end

function E.clean(br)
  local out = {}
  for k, v in Py.items(br or Py.od()) do
    if type(v) == "number" and math.abs(v) >= 0.05 then out[k] = Py.round1(v) end
  end
  return out
end

local SKIP = { "Melee swings", "Auto-attack", "Auto Shot", "Rage gained", "Demon pet", "Pet", "Melee (out of mana)", "Wand" }

function E.rotation_name(cls, key, level, detail)
  local function K(sp) return M.K(sp, cls:lower()) end
  local prefix = ""
  if cls == "Warrior" then
    if key == "arms-warrior" then prefix = "Battle"
    elseif key == "fury-warrior" then prefix = iff(K("Berserker Stance"), "Berserker", "Battle")
    else prefix = iff(K("Defensive Stance"), "Defensive", "Battle") end
    prefix = prefix .. " Stance"
  elseif cls == "Druid" then
    if key == "feral-tank-druid" then prefix = iff(K("Bear Form"), "Bear Form", "Caster (Bear Form at level 10)")
    elseif key == "feral-dps-druid" then prefix = iff(K("Cat Form"), "Cat Form", "Caster (Cat Form at level 20)")
    else prefix = "Caster" end
  elseif cls == "Shaman" then
    prefix = iff(key == "enhancement-shaman", "Melee", "Caster")
  elseif cls == "Hunter" then
    local shots = false
    for k, v in Py.items(detail or Py.od()) do
      if type(v) == "number" and v > 0 and (Py.contains(k, "Shot") or Py.contains(k, "Sting") or Py.contains(k, "Volley")) then shots = true end
    end
    prefix = iff(key ~= "survival-hunter" and shots, "Ranged", "Melee")
  elseif cls == "Paladin" and key == "protection-paladin" and K("Righteous Fury") then
    prefix = "Righteous Fury"
  end
  local agg = Py.od()
  for k, v in Py.items(detail or Py.od()) do
    local skip = type(v) ~= "number" or v <= 0
    if not skip then for _, x in ipairs(SKIP) do if Py.startswith(k, x) then skip = true end end end
    if not skip then
      local nm = Py.replace(Py.replace(Py.split0(k, " ("), " cycle", ""), " x4", "")
      Py.set(agg, nm, Py.get(agg, nm, 0) + v)
    end
  end
  local vals = {}
  for _, v in Py.items(agg) do vals[#vals + 1] = v end
  local tot = psum(vals)
  if not truthy(tot) then tot = 1 end
  local pairs_ = {}
  for k, v in Py.items(agg) do pairs_[#pairs_ + 1] = { k, v } end
  local used = {}
  for _, kv in ipairs(Py.sorted(pairs_, function(a, b) return -a[2] < -b[2] end)) do
    if kv[2] >= 0.03 * tot and #used < 5 then used[#used + 1] = kv[1] end
  end
  local body = iff(#used > 0, table.concat(used, ", "), "auto-attacks only")
  if prefix ~= "" then return prefix .. ": " .. body end
  return body
end

local function raw(br)
  local out = {}
  for k, v in Py.items(br or Py.od()) do if type(v) == "number" then out[k] = v end end
  return out
end

-- payload: {cls = "Mage", role = "dps", talents = {name = rank}, gear = {{slot, equip, type, stats, speed}, ...}}
function E.calculate(p)
  local cls = p.cls
  local talents, points = {}, 0
  for k, v in pairs(p.talents or {}) do
    local r = math.floor(tonumber(v) or 0)
    if r > 0 then talents[k] = r; points = points + r end
  end
  local role = p.role or "dps"
  local level = E.level_for(points)
  M.set_level(level)
  M.CUR_TAL[1] = talents
  local prof = E.gear_profile(p.gear or {}, level)
  local res = { cls = cls, level = level, role = role, points = points }
  local fn = M.FN[cls]
  if not fn then res.unported = "class" return res end
  res.sheet = E.sheet(cls, talents, prof, level)
  local tank = role == "tank" and E.TANK[cls] ~= nil
  if tank then res.unported = "tank" return res end
  local best = nil
  local chart = M.MODE == "chart"
  local cands = {}
  for _, x in ipairs(E.SPECS[cls]) do if x[3] == "dps" then cands[#cands + 1] = x end end
  local function aoe_runs(key)
    local ae, b2 = fn(key, "aoe")
    local aes, b4 = fn(key, "aoe_sus")
    if cls ~= "Paladin" then
      local e1, b3 = fn(key, "elite1")
      if e1 > ae then ae, b2 = e1, b3 end
      local e1s, b5 = fn(key, "elite1_sus")
      if e1s > aes then aes, b4 = e1s, b5 end
    end
    return ae, b2, aes, b4
  end
  local runs = {}
  for _, c in ipairs(cands) do
    local key = c[1]
    M.B[key] = { cls:lower(), talents }; M.G[key] = prof
    local ok, st, b1 = pcall(fn, key, "boss")
    local ae, b2, aes, b4
    if ok then
      local ok2
      ok2, ae, b2, aes, b4 = pcall(aoe_runs, key)
      ok = ok2
      if not ok2 then st = ae end
    end
    if ok then
      runs[#runs + 1] = { key = key, st = st, b1 = b1, ae = ae, b2 = b2, aes = aes, b4 = b4 }
    else
      res.errors = res.errors or {}
      res.errors[#res.errors + 1] = key .. ": " .. tostring(st)
    end
  end
  if #runs > 0 then
    local top = Py.maxby(runs, function(r) return r.st end)
    local pool
    if chart then
      pool = iff(cls == "Hunter" and top.key == "survival-hunter", runs, { top })
    else
      pool = runs
    end
    if cls == "Druid" and top.key == "feral-dps-druid" and truthy(M.R("Cat Form", "avail", "druid")) then
      for _, r in ipairs(pool) do
        if r.key == "balance-druid" then
          M.RESHIFT[1] = true
          local ok, a, b, c, d = pcall(aoe_runs, r.key)
          M.RESHIFT[1] = false
          if not ok then error(a, 0) end
          r.ae, r.b2, r.aes, r.b4 = a, b, c, d
          r.note = "Shifts out of Cat Form to cast, then back: one Cat Form shift per pull is charged."
        end
      end
    end
    local ba = Py.maxby(pool, function(r) return r.ae end)
    local bs = Py.maxby(pool, function(r) return r.aes end)
    best = { st = top.st, rotation = E.rotation_name(cls, top.key, level, top.b1), st_detail = E.clean(top.b1),
      aoe = ba.ae, rotation_aoe = E.rotation_name(cls, ba.key, level, ba.b2), aoe_detail = E.clean(ba.b2),
      aoe_sus = bs.aes, rotation_aoe_sus = E.rotation_name(cls, bs.key, level, bs.b4), aoe_sus_detail = E.clean(bs.b4) }
    if ba.note then best.note_aoe = ba.note end
    if bs.note then best.note_aoe_sus = bs.note end
  end
  res.dps = best
  if role == "heal" and E.HEALER[cls] then res.unported = "heal" end
  local dbg = { runs = {} }
  for i, r in ipairs(runs) do
    dbg.runs[i] = { key = r.key, st = r.st, ae = r.ae, aes = r.aes, b1 = raw(r.b1), b2 = raw(r.b2), b4 = raw(r.b4) }
  end
  res.debug = dbg
  return res
end
