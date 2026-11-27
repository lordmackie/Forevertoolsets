-- Forever Toolset model: Lua port of site/calc/py/engine.py (the Build Calculator's entry point).
-- evaluate(cls, talents, gear_profile, opts) is the model's one entry point (it alone sets the model's state);
-- calculate(payload) takes the same payload as the site ({cls, role, talents, gear}) and returns the same result table.
-- Every class, tank and healer is ported; res.unported is kept only as a guard for a class or role without a model.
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
-- threat function per tank class (Python: the f table in calculate); one per tank class
E.TANK_FN = { Paladin = function(_, t) return M.paladin_tps(t) end,
  Warrior = function(k, t) return M.warrior(k, t, true) end,
  Druid = function(k, t) return M.druid(k, t, true) end,
  Shaman = function(k, t) return M.shaman(k, t, true) end }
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

function E.sheet(cls, talents, prof, level, mode)
  E.reset(mode or "elite", level, talents)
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
  if mc ~= nil then out[#out + 1] = { "Melee crit", Py.f1(mc * 100) .. "%" } end
  if sc ~= nil then out[#out + 1] = { "Spell crit", Py.f1(sc * 100) .. "%" } end
  out[#out + 1] = { "Hit", string.format("%g%%", s.hit) }
  out[#out + 1] = { "Haste", string.format("%g%%", s.haste) }
  out[#out + 1] = { "MP5", s.mp5 }
  if base_mana[cls] then out[#out + 1] = { "Mana", base_mana[cls] * M.lin() + 15 * s.intellect } end
  out[#out + 1] = { "Armor", (prof.stats.armor or 0) + 2 * s.agility }
  if prof.mh then out[#out + 1] = { "Main hand", Py.f1(prof.mh.dps) .. " DPS, " .. Py.f1(prof.mh.speed) .. " s" } end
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

-- =====================================================================================================================
-- The model's one entry point (Python: engine.evaluate). Callers name a class (or a spec), talents and a gear profile;
-- the model's state (level, talents, builds, gear, fight mode, tank damage, Cat Form reshift) is set here and nowhere else.
-- =====================================================================================================================
E.RESULTS = { "st", "aoe", "aoe_sus", "tps", "hps" }     -- single target, burst AoE, sustained AoE, threat, healing
local FIGHTS = { st = { "boss" }, aoe = { "aoe", "elite1" }, aoe_sus = { "aoe_sus", "elite1_sus" } }

local function clear(t) for k in pairs(t) do t[k] = nil end end

-- the model's state for one evaluation (also used by E.sheet)
function E.reset(mode, level, talents)
  M.MODE = mode
  clear(M.B); clear(M.G); clear(M.TANK_DMG)
  M.RESHIFT[1] = false
  M.set_level(level)
  M.CUR_TAL[1] = talents
end

local function pick(value, breakdown, key, note) return { value = value, breakdown = breakdown, rotation = key, note = note } end

-- own rotation: the spec plays its own rotation; survival_ranged: a Survival Hunter may switch to its ranged one
local function own_dps(cls, spec, talents, prof, want, survival_ranged)
  local fn = M.FN[cls]
  M.B[spec] = { cls:lower(), talents }; M.G[spec] = prof
  local function best_of(key, names)
    local out
    for _, n in ipairs(names) do
      local v, br = fn(key, n)
      if out == nil or v > out[1] then out = { v, br, key } end
    end
    return out
  end
  local function names(r) if cls == "Paladin" then return { FIGHTS[r][1] } end return FIGHTS[r] end
  local picks = {}
  for _, r in ipairs({ "st", "aoe", "aoe_sus" }) do if want[r] then picks[r] = best_of(spec, names(r)) end end
  if spec == "survival-hunter" and survival_ranged then
    local rk = "beast-mastery-hunter"                 -- the ranged rotation, played with the Survival build
    M.B[rk] = M.B[spec]; M.G[rk] = prof
    for _, r in ipairs({ "aoe", "aoe_sus", "st" }) do
      if picks[r] then
        local alt = best_of(rk, names(r))
        if alt[1] > picks[r][1] then picks[r] = alt end
      end
    end
  end
  local out = {}
  for r, v in pairs(picks) do out[r] = pick(v[1], v[2], v[3]) end
  return out
end

-- best rotation: every damage rotation the class has, the best per result; fills runs (every candidate) and errors
local function best_dps(cls, talents, prof, tank, runs, errors)
  local fn = M.FN[cls]
  local chart = M.MODE == "chart"
  local cands = {}
  if tank then
    if chart then   -- tests: the DPS Charts rank tank specs by their damage rotation
      for _, x in ipairs(E.SPECS[cls]) do if x[1] == E.TANK[cls] then cands[#cands + 1] = x end end
    end
  else
    for _, x in ipairs(E.SPECS[cls]) do if x[3] == "dps" then cands[#cands + 1] = x end end
  end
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
      errors[#errors + 1] = key .. ": " .. tostring(st)
    end
  end
  if #runs == 0 then return nil end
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
  return { st = pick(top.st, top.b1, top.key), aoe = pick(ba.ae, ba.b2, ba.key, ba.note), aoe_sus = pick(bs.aes, bs.b4, bs.key, bs.note) }
end

-- threat of a tank spec; with runs (the calculator's tank) every scenario is played and its damage kept too:
-- returns tps, dps (the damage of the threat rotation)
local function threat(cls, key, talents, prof, runs)
  local fn, f = M.FN[cls], E.TANK_FN[cls]
  M.B[key] = { cls:lower(), talents }; M.G[key] = prof
  if not runs then
    local st, sb = f(key, "boss")
    local ae, ab = f(key, "aoe")
    local e1, eb = f(key, "elite1")
    if e1 > ae then ae, ab = e1, eb end
    return { st = pick(st, sb, key), aoe = pick(ae, ab, key) }
  end
  for _, tn in ipairs({ "boss", "aoe", "elite1", "aoe_sus", "elite1_sus" }) do
    local base_ = Py.replace(tn, "_sus", "")          -- the model files the tank's damage under the base scenario
    M.TANK_DMG[base_] = nil
    local tps_, tbr_ = f(key, tn)
    local dm_ = M.TANK_DMG[base_]
    if not dm_ then local a, b = fn(key, tn) dm_ = { a, b } end   -- no tank rotation yet: its damage is its threat
    runs[tn] = { { tps_, tbr_ }, dm_ }
  end
  local aoe_t = iff(runs.elite1[1][1] > runs.aoe[1][1], "elite1", "aoe")
  local tps = { st = pick(runs.boss[1][1], runs.boss[1][2], key), aoe = pick(runs[aoe_t][1][1], runs[aoe_t][1][2], key) }
  local dps = { st = pick(runs.boss[2][1], runs.boss[2][2], key), aoe = pick(runs[aoe_t][2][1], runs[aoe_t][2][2], key),
    aoe_sus = pick(runs[aoe_t .. "_sus"][2][1], runs[aoe_t .. "_sus"][2][2], key) }
  return tps, dps
end

-- the best healing rotation among these healer specs: HPS, mana, and the time until out of mana
local function healing(cls, keys, talents, prof)
  local H = ns.Heal
  local hbest
  for _, key in ipairs(keys) do
    M.B[key] = { cls:lower(), talents }; M.G[key] = prof
    local s = H.stats(key)
    for _, g_ in ipairs(H.SPECS[key]) do
      local sp_, info_ = g_(s)
      local hps_, br_, mps_, r_ = H.best_rotation(s, sp_, info_)
      if hbest == nil or hps_ > hbest.hps then hbest = { hps = hps_, br = br_, mps = mps_, r = r_, sp = sp_, s = s, key = key } end
    end
  end
  local s = hbest.s
  local t = H.oom(s, hbest.key, hbest.mps, hbest.r, hbest.sp)
  return { rotation = hbest.key, value = hbest.hps, breakdown = hbest.br, mps = hbest.mps, casts = hbest.r, oom_s = t, mana = s.mana,
    regen = s.mp5 / 5 + s.cast_regen * s.spirit_regen }
end

-- evaluate(cls, talents, gear_profile, opts): opts = {spec, role, mode, results, survival_ranged, char}; see engine.evaluate.
-- spec: own rotation (a rotation it can't play raises); no spec: best rotation (rotations it can't play go to .errors).
function E.evaluate(cls, talents, prof, opts)
  opts = opts or {}
  local points = 0
  for _, v in pairs(talents) do points = points + v end
  local level = E.level_for(points)
  local mode = opts.mode or "elite"
  E.reset(mode, level, talents)
  local want = {}
  for _, r in ipairs(opts.results or E.RESULTS) do want[r] = true end
  local out = { level = level }
  local spec = opts.spec
  if spec then
    if want.st or want.aoe or want.aoe_sus then out.dps = own_dps(cls, spec, talents, prof, want, opts.survival_ranged) end
    if want.tps and E.TANK[cls] == spec then out.tps = threat(cls, spec, talents, prof) end
    if want.hps and ns.Heal.SPECS[spec] then out.hps = healing(cls, { spec }, talents, prof) end
    if opts.char then out.char = M.char(spec) end
    return out
  end
  local role = opts.role or "dps"
  local tank = role == "tank" and E.TANK[cls] ~= nil
  out.runs, out.errors = {}, {}
  out.dps = best_dps(cls, talents, prof, tank, out.runs, out.errors)
  if tank then
    out.tank_runs = {}
    local dps
    out.tps, dps = threat(cls, E.TANK[cls], talents, prof, out.tank_runs)
    if mode ~= "chart" then
      for _, r in pairs(dps) do r.note = "Tank rotation: abilities chosen for threat, not damage." end
      out.dps = dps
    end
  end
  if role == "heal" and E.HEALER[cls] then out.hps = healing(cls, E.HEALER[cls], talents, prof) end
  return out
end

-- The Build Calculator: payload {cls = "Mage", role = "dps", talents = {name = rank}, gear = {{slot, equip, type, stats, speed}, ...}}
-- -> the site's result table. mode "chart" is for the golden tests.
function E.calculate(p, mode)
  mode = mode or "elite"
  local cls = p.cls
  local talents, points = {}, 0
  for k, v in pairs(p.talents or {}) do
    local r = math.floor(tonumber(v) or 0)
    if r > 0 then talents[k] = r; points = points + r end
  end
  local role = p.role or "dps"
  local level = E.level_for(points)
  local prof = E.gear_profile(p.gear or {}, level)
  local res = { cls = cls, level = level, role = role, points = points }
  if not M.FN[cls] then res.unported = "class" return res end
  res.sheet = E.sheet(cls, talents, prof, level, mode)
  if role == "tank" and E.TANK[cls] ~= nil and not E.TANK_FN[cls] then res.unported = "tank" return res end
  local ev_role = role
  if role == "heal" and E.HEALER[cls] then
    for _, key in ipairs(E.HEALER[cls]) do if not ns.Heal.SPECS[key] then res.unported = "heal"; ev_role = "dps" end end
  end
  local ev = E.evaluate(cls, talents, prof, { role = ev_role, mode = mode })
  if #ev.errors > 0 then res.errors = ev.errors end
  local function name(r) return E.rotation_name(cls, r.rotation, level, r.breakdown) end
  local d, best = ev.dps, nil
  if d then
    best = { st = d.st.value, rotation = name(d.st), st_detail = E.clean(d.st.breakdown),
      aoe = d.aoe.value, rotation_aoe = name(d.aoe), aoe_detail = E.clean(d.aoe.breakdown),
      aoe_sus = d.aoe_sus.value, rotation_aoe_sus = name(d.aoe_sus), aoe_sus_detail = E.clean(d.aoe_sus.breakdown) }
    if d.st.note then                    -- a tank: the threat rotation's damage, named after its threat
      best.note = d.st.note
      best.rotation, best.rotation_aoe = name(ev.tps.st), name(ev.tps.aoe)
    else
      if d.aoe.note then best.note_aoe = d.aoe.note end
      if d.aoe_sus.note then best.note_aoe_sus = d.aoe_sus.note end
    end
  end
  if ev.tps then
    local t = ev.tps
    res.tps = { st = t.st.value, aoe = t.aoe.value, st_detail = E.clean(t.st.breakdown), aoe_detail = E.clean(t.aoe.breakdown),
      rotation = name(t.st), rotation_aoe = name(t.aoe) }
    if cls == "Druid" and level < 10 then
      res.tps.note = "No Bear Form until level 10, so this is the threat from casting."
    end
  end
  res.dps = best
  if ev.hps then
    local h = ev.hps
    local casts = {}
    for k, v in Py.items(h.casts) do if v > 1e-9 then casts[k] = Py.round1(v * 60) end end
    res.hps = { hps = h.value, oom_s = h.oom_s, mana = h.mana, spend = h.mps, detail = E.clean(h.breakdown), casts = casts }
  end
  local dbg = { runs = {} }
  for i, r in ipairs(ev.runs) do
    dbg.runs[i] = { key = r.key, st = r.st, ae = r.ae, aes = r.aes, b1 = raw(r.b1), b2 = raw(r.b2), b4 = raw(r.b4) }
  end
  if ev.tank_runs then
    dbg.tank = {}
    for tn, v in pairs(ev.tank_runs) do
      dbg.tank[tn] = { tps = v[1][1], tps_br = raw(v[1][2]), dps = v[2][1], dps_br = raw(v[2][2]) }
    end
  end
  if ev.hps then
    local casts = {}
    for k, v in Py.items(ev.hps.casts) do casts[k] = v end
    dbg.heal = { key = ev.hps.rotation, hps = ev.hps.value, br = raw(ev.hps.breakdown), mps = ev.hps.mps, casts = casts }
  end
  res.debug = dbg
  return res
end
