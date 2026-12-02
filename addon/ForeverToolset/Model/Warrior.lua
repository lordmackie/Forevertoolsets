-- Forever Toolset model: Warrior damage and Protection threat (port of warrior() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, K = M.R, M.K
local max, min, exp = math.max, math.min, math.exp

local function vsum(d)
  local xs = {}
  for _, v in Py.items(d) do xs[#xs + 1] = v end
  return Py.sum(xs)
end

-- The Protection Warrior's defense skill, and dodge, parry and block in percent against a mob of your level, block value:
-- see model.py's warrior_defense.
local function warrior_defense(s, T)
  local defense = 5 * M.LV + s.defense + 4 * T("Anticipation", 0)
  local d = (defense - 5 * M.LV) * 0.04
  local shield = truthy(s.g.shield)
  return { defense = defense,
    dodge = Py.get(M.BASE_DODGE, "Warrior", 0) + s.agility / M.agi_per_pct("Warrior") + s.dodge + d,
    parry = 5 + s.parry + T("Deflection", 0) + d,
    block = iff(shield, 5 + s.block_rating + T("Shield Specialization", 0) + d, 0.0),
    block_value = s.block + s.strength / 20 }
end

-- The Warrior's stats step (see M.stats): Battle Shout; attack power, melee crit (Cruelty, Weaponmaster) and hit
local function warrior_stats(key, buffs)
  if buffs == nil then buffs = true end
  local s = M.char(key)
  if buffs then s.attack_power = s.attack_power + 241 * R("Battle Shout", nil, "warrior") end   -- Battle Shout (self)
  local T = M.Tget(s.tal); local w = s.g.mh
  local wm_ = truthy(T("Weaponmaster"))
  local v = { ap = M.attack_power(s), mcrit = M.melee_crit(s, T("Cruelty", 0) + iff(wm_ and (w.type == "Axe" or w.type == "Polearm"), 5, 0)),
    hit = s.hit, reads = M.MELEE_READS }
  if key == "protection-warrior" then
    local d = warrior_defense(s, T)
    v.defense = d.defense; v.dodge = d.dodge; v.parry = d.parry; v.block = d.block; v.block_value = d.block_value
    v.reads = M.cat(M.MELEE_READS, { "defense", "dodge", "parry", "block", "block_value" })
  end
  return s, v
end

local function warrior(key, tname, tps, sunder)
  tps, sunder = tps or false, sunder or false
  local t = M.TGT[tname]; local n = t.n
  local s, v = warrior_stats(key)
  local tal = s.tal; local g = s.g; local T = M.Tget(tal)
  local prot = key == "protection-warrior"
  -- stances: Defensive Stance at level 10, Berserker Stance at 30; until then Battle Stance
  local stance
  if key == "arms-warrior" then stance = "battle"
  elseif key == "fury-warrior" then stance = iff(K("Berserker Stance"), "berserker", "battle")
  else stance = iff(K("Defensive Stance"), "defensive", "battle") end
  local defensive = stance == "defensive"
  local w = g.mh; local spd = w.speed; local two = w.twohand
  local oh = g.oh
  local oh_mult = iff(oh ~= nil, 0.5 * (1 + 0.05 * T("Dual Wield Specialization", 0)), 0)
  local ap = v.ap
  local wm_ = truthy(T("Weaponmaster"))
  local crit = v.mcrit
  local ign = iff(wm_ and (w.type == "Mace" or w.type == "Staff"), 0.15, 0)
  local Mt = M.Melee.new(t, s.hit, s.expertise, crit, oh ~= nil, prot)
  local MO
  if oh then MO = M.Melee.new(t, s.hit + (10 / 3) * T("Furious Precision", 0), s.expertise, crit, true) end
  local sunder_casts = iff(sunder, 5 + max(0.0, M.FIGHT - 7.5) / 30, 0.0)
  local sunder_red = 0.0
  if sunder then sunder_red = 5 * 450 * R("Sunder Armor") * max(0.0, 1 - 6 / M.FIGHT) end
  local arm = M.armor_mult(Py.copy(t, { armor = max(0.0, t.armor - sunder_red) }), ign)
  local dmg_mult = 1 + iff(two, 0.02 * T("Two-Handed Weapon Specialization", 0), 0) + iff(defensive and truthy(T("Bastion")), 0.10, 0)
    - iff(defensive, 0.10, 0)
  if truthy(T("Death Wish")) then dmg_mult = dmg_mult + 0.20 * M.up(30, 180) end
  local crit_reck
  if K("Recklessness") and not prot then crit_reck = M.up(15, 1800) else crit_reck = 0 end
  local cm_ab = 2 + 0.1 * T("Impale", 0)
  local haste = 1 + s.haste / 100
  local flurry = iff(T("Flurry") == 3, 0.30, 0.10 * T("Flurry", 0))
  local function mix(MM)
    local a, ca = MM:white(); local b, cb = MM:white(nil, 1.0)
    local u = crit_reck
    return (1 - u) * a + u * b, (1 - u) * ca + u * cb
  end
  local wm, cshare = mix(Mt)
  if truthy(flurry) then haste = haste * (1 + flurry * (1 - (1 - cshare) ^ 3)) end
  local swing = w.dps * spd + ap / 14 * spd
  local norm = two and 3.3 or (w.type == "Dagger" and 1.7 or 2.4)
  local wn = w.dps * spd + ap / 14 * norm
  local swings = haste / spd
  if wm_ and w.type == "Sword" then swings = swings * (1 + 0.05 * T("Weaponmaster") / 5 * Mt.land_w) end
  local white = swings * swing * wm * arm
  local osw, own, oswings, owm, ocs, MOq, owm_q, ocs_q
  if oh then
    osw = (oh.dps * oh.speed + ap / 14 * oh.speed) * oh_mult
    own = (oh.dps * oh.speed + ap / 14 * 2.4) * oh_mult
    oswings = haste / oh.speed
    owm, ocs = mix(MO)
    MOq = M.Melee.new(t, s.hit + (10 / 3) * T("Furious Precision", 0), s.expertise, crit, false)
    owm_q, ocs_q = mix(MOq)
    white = white + oswings * osw * owm * arm
  end
  local br = Py.od()
  -- ---- rage ----
  local rage_mh = iff(two, 4.5, 3.46) * spd * (Mt.land_w + cshare)
  local rage = swings * rage_mh
  if oh then
    local rage_oh = 1.73 * oh.speed * (MO.land_w + ocs) * (1 + 0.1 * T("Dual Wield Specialization", 0))
    rage = rage + oswings * rage_oh
    rage = rage + oswings * MO.land_w * 0.6 * T("Unbridled Wrath", 0) / 5
  end
  rage = rage + swings * Mt.land_w * 0.6 * T("Unbridled Wrath", 0) / 5
  rage = rage + (iff(truthy(T("Anger Management")), 1 / 3, 0) + 20 / 60 * R("Bloodrage", "avail"))
  if truthy(T("Reckless Swings")) then rage = rage + 20 / 15 end
  if truthy(T("Improved Berserker Rage")) then rage = rage + 10 / 30 end
  local shield = truthy(g.shield)
  local rev_rate, sb_rate, unscaled_rage = 1 / 5, 0.0, 0.0
  if prot then
    -- rage from hits taken, Shield Specialization, Master of Defense, Revenge's triggers: see model.py
    local in_sw = iff(tname == "boss", 1, 4) / 2.0
    local tb = M.tank_hits(t, v.defense, v.dodge, v.parry, v.block)
    rage = rage + M.rage_taken(t, tname, tb, iff(defensive, 0.9, 1.0))
    unscaled_rage = in_sw * (tb.block * 5 * T("Shield Specialization", 0) / 5
      + (tb.dodge + tb.parry) * 5 * T("Master of Defense", 0) / 2 * b2n(shield))
    rage = rage + unscaled_rage
    local trig = in_sw * (tb.block + tb.dodge + tb.parry)
    if trig > 0 then rev_rate = 1 / (5 + exp(-5 * trig) / trig) else rev_rate = 0.0 end
    if shield and truthy(R("Shield Block", "avail")) then sb_rate = 1 / 5 - rev_rate else sb_rate = 0.0 end
  end
  local ym = Mt:yellow(cm_ab, Mt.crit + crit_reck)
  -- ---- abilities: {name, dmg per use, extra, rage, rate cap /s} ----
  local abil = {}
  if truthy(T("Mortal Strike")) then abil[#abil + 1] = { "Mortal Strike", (wn + 160 * R("Mortal Strike", nil, nil, true)) * arm * ym, 0, 30, 1 / 6 } end
  if truthy(T("Bloodthirst")) then abil[#abil + 1] = { "Bloodthirst", (0.45 * ap + 48 * R("Bloodthirst", nil, nil, true)) * arm * ym, 0, 30, 1 / 6 } end
  if truthy(T("Shield Slam")) and shield then
    local bv = s.block + s.strength / 20
    abil[#abil + 1] = { "Shield Slam", (655 * R("Shield Slam", nil, nil, true) + bv) * ym, 0, 20, 1 / 6 }
  end
  if stance == "battle" and truthy(R("Overpower", "avail")) then
    local op_rate = min(1 / 5, swings * Mt.land_w * 0.2 * T("Bloodthrill", 0) / 2 + swings * Mt.dodge)
    abil[#abil + 1] = { "Overpower", (wn + 35 * R("Overpower")) * arm
      * Mt:yellow(cm_ab, Mt.crit + 0.25 * T("Improved Overpower", 0) + crit_reck, true), 0, 5, op_rate }
  end
  if stance == "defensive" and truthy(R("Revenge", "avail")) then
    local rev = (153 * R("Revenge") + 0.25 * ap) * (1 + 0.20 * T("Improved Revenge", 0)) * arm * ym
    abil[#abil + 1] = { "Revenge", rev, 0, 5, rev_rate }
    if sb_rate > 0 then abil[#abil + 1] = { "Revenge (after Shield Block)", rev, 0, 5 + 10, sb_rate } end
  end
  if stance == "berserker" and truthy(R("Whirlwind", "avail")) then
    local ww_cd = 10 - T("Improved Whirlwind", 0)
    local both = wn + iff(oh ~= nil, own, 0)
    local ww = both * arm * ym * (1 + 0.15 * T("Improved Whirlwind", 0))
    abil[#abil + 1] = { "Whirlwind", ww + (both * arm * ym) * (min(n, 4) - 1), 0, 25, 1 / ww_cd }
  end
  if stance ~= "defensive" and truthy(R("Slam", "avail")) and (truthy(T("Mortal Strike")) or truthy(T("Improved Slam")) or two) then
    local slam_cd = 15 - 2.5 * T("Improved Slam", 0)
    abil[#abil + 1] = { "Slam", (swing + 87 * R("Slam")) * arm * ym, 0, 15, 1 / slam_cd }
  end
  if truthy(T("Spearing Strike")) then abil[#abil + 1] = { "Spearing Strike", 0.75 * wn * arm * ym, 0, 15, 1 / 20 } end
  if stance == "battle" and truthy(R("Rend", "avail")) then
    abil[#abil + 1] = { "Rend", 147 * R("Rend") * (1 + 0.35 * T("Improved Rend", 0) / 3) * Mt.land_y * (1 + Mt.crit), 0, 10, 1 / 21 }
  end
  if stance ~= "berserker" and truthy(R("Thunder Clap", "avail")) and (n > 1 or not tps) then
    abil[#abil + 1] = { "Thunder Clap", 103 * R("Thunder Clap") * min(n, 4) * Mt.land_y * (1 + Mt.crit), 0,
      20 - 2 * T("Improved Thunder Clap", 0), 1 / 6 }
  end
  if n > 1 and stance == "battle" and truthy(T("Sweeping Strikes")) then
    abil[#abil + 1] = { "Sweeping Strikes", 5 * swing * arm * wm, 0, 10, 1 / 30 }
  end
  local has_rend = false
  for _, a_ in ipairs(abil) do if a_[1] == "Rend" then has_rend = true end end
  if truthy(T("Bloodthrill")) and has_rend then                 -- Bloodthrill's Overpowers need Rend: keep it up first
    abil = Py.sorted(abil, function(a, b) return a[1] == "Rend" and b[1] ~= "Rend" end)
  elseif truthy(T("Bloodthrill")) and stance == "battle" then   -- no Rend yet: no Bloodthrill Overpowers
    local na = {}
    for i, a_ in ipairs(abil) do
      na[i] = { a_[1], a_[2], a_[3], a_[4], iff(a_[1] == "Overpower", min(1 / 5, swings * Mt.dodge), a_[5]) }
    end
    abil = na
  end
  local focused = T("Focused Rage", 0)
  -- Deep Wounds: 60% of average weapon damage over 12 s, kept up by crits (bleed, no armor)
  if truthy(T("Deep Wounds")) then
    local rs = {}
    for i, a in ipairs(abil) do rs[i] = a[5] end
    local crit_rate = swings * cshare + Py.sum(rs) * Mt.crit + iff(oh ~= nil, oh and oswings * ocs or 0, 0)
    Py.set(br, "Deep Wounds", 0.6 * T("Deep Wounds") / 3 * (w.dps * spd + ap / 14 * spd) / 12 * (1 - exp(-crit_rate * 12))
      * min(n, 1 + (n - 1) * 0.5) * (1 + Mt.crit))
  end
  if tps and prot then
    local S = 1 + iff(defensive, 0.80 + 0.2 * T("Defiance", 0) / 3, 0)
    local land = Mt.land_y
    local items = {}
    for _, a in ipairs(abil) do
      local name, dmg, cost, rate = a[1], a[2], a[4], a[5]
      local val = iff(name:sub(1, 7) == "Revenge", 2.25 * dmg, dmg) * dmg_mult
      if name == "Shield Slam" then val = dmg * dmg_mult + 255 * R("Shield Slam", nil, nil, true) * land end
      items[#items + 1] = { name = name, val = val * S, dmg = dmg * dmg_mult, cost = max(0, cost - focused), cap = rate, gcd = 1.5 }
    end
    local sund = (206 * R("Sunder Armor") + 0.05 * ap) * land
    if truthy(R("Sunder Armor", "avail")) then
      items[#items + 1] = { name = "Sunder Armor", val = sund * S, dmg = 0.0, cost = max(0, 15 - T("Improved Sunder Armor", 0) - focused), cap = 1 / 1.5, gcd = 1.5 }
    end
    if n > 1 and truthy(R("Demoralizing Shout", "avail")) then
      items[#items + 1] = { name = "Demoralizing Shout", val = 43 * R("Demoralizing Shout") * min(n, 4) * S, dmg = 0.0,
        cost = max(0, 10 - focused), cap = 1 / 1.5, gcd = 1.5 }
    end
    if n > 1 and truthy(R("Cleave", "avail")) then
      local cl_dmg = ((swing + 50 * R("Cleave")) * arm * ym * 2 - swing * wm * arm) * dmg_mult
      items[#items + 1] = { name = "Cleave", val = (cl_dmg + 96 * R("Cleave") * land) * S, dmg = cl_dmg, cost = max(0, 20 - focused) + rage_mh,
        cap = swings, gcd = 0.0 }
    else
      local hs_dmg = ((swing + 157 * R("Heroic Strike")) * arm * ym - swing * wm * arm) * dmg_mult
      items[#items + 1] = { name = "Heroic Strike", val = (hs_dmg + 150 * R("Heroic Strike") * land) * S, dmg = hs_dmg,
        cost = max(0, 15 - T("Improved Heroic Strike", 0) - focused) + rage_mh, cap = swings, gcd = 0.0 }
    end
    local r = M.lp_alloc(items, rage)
    local dm = Py.od()
    Py.set(dm, "Melee swings", white * dmg_mult)
    if br["Deep Wounds"] ~= nil then Py.set(dm, "Deep Wounds", br["Deep Wounds"]) end
    for _, it in ipairs(items) do
      if r[it.name] > 1e-9 and it.dmg > 0 then Py.set(dm, it.name, r[it.name] * it.dmg) end
    end
    M.TANK_DMG[tname] = { vsum(dm), dm }
    local th = Py.od()
    Py.set(th, "Melee swings", white * dmg_mult * S)
    for _, it in ipairs(items) do
      if r[it.name] > 1e-9 then Py.set(th, it.name, r[it.name] * it.val) end
    end
    local unscaled = 5 * (20 / 60 * b2n(K("Bloodrage")) + unscaled_rage)
    Py.set(th, "Rage gained (Bloodrage, Shield Specialization, Master of Defense)", unscaled)
    return vsum(th), th
  end
  -- Rage and global cooldowns go to the abilities that give the most damage (linear program)
  local hs_cost = 15 - T("Improved Heroic Strike", 0)
  local cleave = n > 1 and truthy(R("Cleave", "avail"))
  local q_name = iff(cleave, "Cleave", "Heroic Strike")
  local q_cost = iff(cleave, 20 + rage_mh, hs_cost + rage_mh)
  local q_dmg
  if cleave then q_dmg = (swing + 50 * R("Cleave")) * arm * ym * 2 - swing * wm * arm
  else q_dmg = (swing + 157 * R("Heroic Strike")) * arm * ym - swing * wm * arm end
  local q_ok = R(q_name, "avail") > 0
  rage = rage - sunder_casts * max(0, 15 - T("Improved Sunder Armor", 0) - focused) / M.FIGHT
  local gcd_budget = 1.0 - sunder_casts * 1.5 / M.FIGHT
  local rend_first = truthy(T("Bloodthrill")) and has_rend
  local q, extra_white, extra_rage = 0.0, 0.0, 0.0
  local uw = 0.6 * T("Unbridled Wrath", 0) / 5
  local uw_ab = 0.0
  local items, alloc
  for _ = 1, iff(oh ~= nil or truthy(uw), 6, 1) do
    extra_rage = uw_ab
    if oh then
      local land_q = (1 - q) * (MO.land_w + ocs) + q * (MOq.land_w + ocs_q)
      extra_rage = extra_rage + (oswings * 1.73 * oh.speed * (land_q - (MO.land_w + ocs)) * (1 + 0.1 * T("Dual Wield Specialization", 0))
        + oswings * q * (MOq.land_w - MO.land_w) * uw)
      extra_white = oswings * osw * arm * q * (owm_q - owm)
    end
    items = {}
    for _, a in ipairs(abil) do
      local nm, dmg, cost, rate = a[1], a[2], a[4], a[5]
      items[#items + 1] = { name = nm, val = dmg * dmg_mult, cost = max(0, cost - focused), cap = rate, gcd = 1.5,
        lo = iff(rend_first and nm == "Rend", rate, 0.0) }
    end
    if q_ok then items[#items + 1] = { name = q_name, val = q_dmg * dmg_mult, cost = q_cost, cap = swings, gcd = 0.0 } end
    alloc = M.lp_alloc(items, rage + extra_rage, max(0.0, gcd_budget))
    q = iff(truthy(swings), (alloc[q_name] or 0.0) / swings, 0.0)
    local xs = {}
    for _, it in ipairs(items) do
      if it.gcd > 0 and it.name ~= "Rend" and it.name ~= "Thunder Clap" and it.name ~= "Sweeping Strikes" then xs[#xs + 1] = alloc[it.name] end
    end
    uw_ab = uw * Mt.land_y * Py.sum(xs)
  end
  for _, it in ipairs(items) do
    if alloc[it.name] > 1e-9 then Py.set(br, it.name, alloc[it.name] * it.val) end
  end
  if truthy(T("Deep Wounds")) then
    local xs = {}
    for _, it in ipairs(items) do if it.gcd > 0 then xs[#xs + 1] = alloc[it.name] end end
    local crit_rate = swings * cshare + Py.sum(xs) * Mt.crit + (alloc[q_name] or 0.0) * Mt.crit + iff(oh ~= nil, oh and oswings * ocs or 0, 0)
    Py.set(br, "Deep Wounds", 0.6 * T("Deep Wounds") / 3 * (w.dps * spd + ap / 14 * spd) / 12 * (1 - exp(-crit_rate * 12))
      * min(n, 1 + (n - 1) * 0.5) * (1 + Mt.crit))
  end
  if sunder then Py.set(br, "Sunder Armor (5 stacks kept up)", 0.0) end
  Py.set(br, "Melee swings", (white + extra_white) * dmg_mult)
  local total = vsum(br)
  if not sunder and n == 1 and M.WAR_SUNDER_OPTION and truthy(R("Sunder Armor", "avail")) then
    local v2, br2 = M.warrior(key, tname, false, true)
    if v2 > total then
      Py.pop(br2, "Sunder Armor (5 stacks kept up)")
      return v2, M.show_gain(br2, v2, v2 - total, "Sunder Armor (armor removed)")
    end
  end
  return total, br
end

M.warrior = M.with_fight(warrior)
M.FN.Warrior = M.warrior
M.STATS.Warrior = warrior_stats
