-- Forever Toolset model: Hunter damage (port of hunter() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, mk = M.R, M.mk
local max, min, exp = math.max, math.min, math.exp

M.HUNTER_COST = { ["Arcane Shot"] = 0.11 * 1342, ["Summon Hawk"] = 0.11 * 1342, ["Serpent Sting"] = 250, ["Aimed Shot"] = 310,
  ["Sniper Shot"] = 365, ["Multi-Shot"] = 0.139 * 1342, ["Volley"] = 490, ["Explosive Trap"] = 520, ["Immolation Trap"] = 245 }
local HUNTER_COST = M.HUNTER_COST

function M.hcost(name)
  local c = R(name, "cost", "hunter")
  if c > 0 then return c end
  return 1.0
end

-- Python dict(a, **b) of ordered dicts
local function merged(a, b)
  local o = Py.od(a)
  for k, v in Py.items(b) do Py.set(o, k, v) end
  return o
end

M.HUNTER_READS = M.cat(M.MELEE_READS, { "intellect", "spirit", "rap", "mp5", "mana" })

-- The Hunter's stats step (see M.stats): Aspect of the Hawk, Hunter's Mark, Trueshot Aura; Lightning Reflexes;
-- ranged and melee attack power (Careful Aim), melee crit (Lethal Attacks), hit (Surefooted)
local function hunter_stats(key, buffs)
  if buffs == nil then buffs = true end
  local s = M.char(key)
  -- Hunter's Mark: 15/35/60/90 by rank (Dec 4 hotfix, Wowhead Forever)
  if buffs then
    s.ranged_attack_power = s.ranged_attack_power + (120 * R("Aspect of the Hawk", nil, "hunter") + 90 * R("Hunter's Mark", nil, "hunter"))
  end
  local T = M.Tget(s.tal)
  if truthy(T("Lightning Reflexes")) then s.agility = s.agility * (1 + 0.03 * T("Lightning Reflexes")) end
  -- Trueshot Aura: 18/30/45/68/90 by rank (Dec 4 hotfix). 90 is Blizzard's, 30 Wowhead's; ranks 1, 3, 4 are estimates (0.9 of the old values)
  if buffs and truthy(T("Trueshot Aura")) then
    s.ranged_attack_power = s.ranged_attack_power + 90 * R("Trueshot Aura", nil, "hunter", true)
  end
  local rap = 2 * M.LV - 10 + 2 * s.agility + s.ranged_attack_power + s.attack_power + s.intellect * 0.2 * T("Careful Aim", 0)
  local map_ = M.attack_power(s) + s.intellect * 0.2 * T("Careful Aim", 0) + 120 * 0
  return s, { rap = rap, ap = map_, mcrit = M.melee_crit(s, T("Lethal Attacks", 0)), hit = s.hit + T("Surefooted", 0), reads = M.HUNTER_READS }
end

local function hunter(key, tname)
  local t = M.TGT[tname]; local n = t.n
  local s, v = hunter_stats(key)
  local tal = s.tal; local g = s.g; local T = M.Tget(tal)
  local rap = v.rap
  local map_ = v.ap
  local crit = v.mcrit
  local hit = v.hit
  local pet = not truthy(T("Lone Wolf"))
  local gen = 1 + 0.01 * T("Focused Fire", 0) * b2n(pet) + iff(not pet, 0.15, 0) + 0.01 * T("Improved Tracking", 0)   -- Lone Wolf 15% (Dec 4 hotfix)
  local cm_r = 2 + 0.06 * T("Mortal Shots", 0) * 1.0
  local rws = 1 + 0.01 * T("Ranged Weapon Specialization", 0)
  local RT = M.Melee.new(Py.copy(t, { glance = 0, parry = 0 }), hit, 0, crit)       -- ranged: no glancing, no parry
  local arm = M.armor_mult(t)
  local r = g.ranged or { dps = 0.0, speed = 3.0 }; local rs = r.speed
  local has_r = g.ranged ~= nil
  local haste = 1 + s.haste / 100
  local rf = M.up(15, 300 - 60 * T("Rapid Killing", 0)) * R("Rapid Fire", "avail")
  local da = T("Deadly Aspects", 0) * 0.02
  local shot = ((r.dps + M.AMMO_DPS * M.lin()) * rs + rap / 14 * rs) * b2n(has_r)
  local ym = RT:yellow(cm_r)
  local br = Py.od()
  local v, share
  -- ----- ranged rotation -----
  local shots = haste * (1 + 0.4 * rf) / rs
  if truthy(da) then shots = shots * (1 + 0.3 * (1 - exp(-da * shots * 12))) end
  local cmult = 1 - 0.03 * T("Efficiency", 0)

  -- Instant shots on the main target, as {name, damage, cast time, casts per second}: Summon Hawk (shares
  -- Arcane Shot's cooldown; Dec 4 hotfix about -25%: Wowhead Forever ranks 24/35/64/81 + 0.04 RAP), Arcane Shot (Dec 4 hotfix: about -30%, top rank 196), Serpent Sting
  local function main_shots()
    local ent = {}
    if truthy(T("Summon Hawk")) then
      local hawk = 4 * (81 * R("Summon Hawk", nil, nil, true) + 0.04 * rap) * (1 + 0.03 * T("Unleashed Fury", 0)) * arm
        * (1 + (crit + 0.02 * T("Ferocity", 0)))
      ent[#ent + 1] = { "Summon Hawk", hawk, 1.5, 2 / 18 }
      ent[#ent + 1] = { "Arcane Shot", (196 * R("Arcane Shot") + 0.15 * rap) * (M.spell_mult(t, hit, crit, cm_r)), 1.5, 1 / 18 }
    else
      ent[#ent + 1] = { "Arcane Shot", (196 * R("Arcane Shot") + 0.15 * rap) * (M.spell_mult(t, hit, crit, cm_r)), 1.5,
        1 / (6 - 0.3 * T("Improved Arcane Shot", 0)) }
    end
    -- Serpent Sting: each of its 5 ticks gains 5% of attack power (launch notes)
    ent[#ent + 1] = { "Serpent Sting", (675 * R("Serpent Sting") + 0.25 * rap) * (1 + 0.067 * T("Improved Stings", 0)) * (M.spell_mult(t, hit, crit)),
      1.5, 1 / 15 }
    return ent
  end

  if n == 1 then
    Py.set(br, "Auto Shot", shots * shot * arm * ym * rws)
    local ent = {}
    if truthy(T("Sniper Shot")) then
      ent[#ent + 1] = { "Sniper Shot", (shot + 590 * R("Sniper Shot", nil, nil, true)) * arm * ym * rws, 4.0 / haste, 1 / 15 }
    end
    if truthy(R("Aimed Shot", "avail")) and has_r then
      ent[#ent + 1] = { "Aimed Shot", (shot + 350 * R("Aimed Shot")) * arm * ym * rws * (1 + 0.05 * T("Barrage", 0)), 2.0 / haste, 1 / 6 }
    end
    for _, e in ipairs(main_shots()) do ent[#ent + 1] = e end
    local auto_dps = br["Auto Shot"] * gen
    local lp = {}
    for _, e in ipairs(ent) do
      local name, dmg, ct, rate = e[1], e[2], e[3], e[4]
      if dmg > 0 then
        lp[#lp + 1] = mk(name, "rate", max(0.0, dmg * gen - iff(ct > 1.5, auto_dps * ct, 0)), max(ct, 1.5),
          { fixed_ct = true, rate = rate, cost_lv = HUNTER_COST[name] * M.hcost(name) })
      end
    end
    v, share = M.rot_mana(key, s, lp, 1.0, cmult)
    local a = Py.od(); Py.set(a, "Auto Shot", auto_dps)
    br = merged(a, share)                                  -- each shot net of the Auto Shots it delays
  else
    local ms = (shot + 150 * M.lin()) * arm * ym * rws * (1 + 0.05 * T("Barrage", 0)) * 3 * R("Multi-Shot", "avail")
    Py.set(br, "Multi-Shot", ms / 6 * gen)
    local trap = (236 + 330) * R("Explosive Trap") * 4 * (M.spell_mult(t, hit, crit))
    Py.set(br, "Explosive Trap", trap / 30 * gen)
    local vol = 112 * R("Volley") * 6 * 4 * (M.spell_mult(t, hit, crit, cm_r)) * (1 + 0.05 * T("Barrage", 0))
    local auto = shots * shot * arm * ym * rws * gen
    -- Volley: 30 s cooldown (Dec 4 hotfix). The spare GCDs go to the main target's instant shots (Aimed Shot is
    -- left out: assumed to share Multi-Shot's cooldown)
    local lp0 = { mk("Multi-Shot", "cd", ms * gen, 1.5, { fixed_ct = true, cd = 6, cost_lv = HUNTER_COST["Multi-Shot"] * M.lin() }),
      mk("Explosive Trap", "cd", trap * gen, 1.5, { fixed_ct = true, cd = 30, cost_lv = HUNTER_COST["Explosive Trap"] * M.hcost("Explosive Trap") }),
      mk("Volley", "cd", max(0.0, vol * gen - auto * 6 / haste), 6 / haste, { fixed_ct = true, cd = 30, cost_lv = HUNTER_COST["Volley"] * M.hcost("Volley") }) }
    for _, e in ipairs(main_shots()) do
      local name, dmg, rate = e[1], e[2], e[4]
      lp0[#lp0 + 1] = mk(name, "rate", dmg * gen, 1.5, { fixed_ct = true, rate = rate, cost_lv = HUNTER_COST[name] * M.hcost(name) })
    end
    local lp = {}
    for _, e in ipairs(lp0) do if e.dmg > 0 then lp[#lp + 1] = e end end
    v, share = M.rot_mana(key, s, lp, 1.0, cmult)
    local a = Py.od(); Py.set(a, "Auto Shot", auto)
    br = merged(a, share)
  end
  local xs = {}
  for _, x in Py.items(br) do if type(x) == "number" then xs[#xs + 1] = x end end
  local ranged_total = Py.sum(xs)
  -- ----- Survival: melee -----
  local total = ranged_total
  if key == "survival-hunter" or not has_r then
    local w = g.mh; local spd = w.speed; local ohw = g.oh
    local map_m = map_ + 110 * R("Aspect of the Beast")
    local Mt = M.Melee.new(t, hit, s.expertise, crit, ohw ~= nil)
    local cm_m = 2 + 0.06 * T("Predator's Edge", 0)
    local ab_crit = Mt.crit + 0.02 * T("Savage Strikes", 0)
    local swing = w.dps * spd + map_m / 14 * spd
    local wn = w.dps * spd + map_m / 14 * (w.twohand and 3.3 or (w.type == "Dagger" and 1.7 or 2.4))
    local wmult, csh = Mt:white()
    local hz = haste * (1 + 0.4 * rf)
    if truthy(da) then hz = hz * (1 + 0.3 * (1 - exp(-da * hz / spd * 12))) end
    local sw = hz / spd
    local mb = Py.od()
    Py.set(mb, "Melee swings", sw * swing * wmult * arm)
    local osw_rate = 0
    if ohw then
      local osw = (ohw.dps * ohw.speed + map_m / 14 * ohw.speed) * 0.5 * (1 + 0.1 * T("Predator's Edge", 0))
      osw_rate = hz / ohw.speed
      mb["Melee swings"] = mb["Melee swings"] + osw_rate * osw * wmult * arm
    end
    local yab = Mt:yellow(cm_m, ab_crit)
    local raptor = (swing + 70 * R("Raptor Strike")) * arm * yab - swing * wmult * arm
    local strider = wn * arm * yab
    local hits = (sw + osw_rate) * Mt.land_w
    local mongoose_rate = min(1 / 5, hits * 0.05 * T("Expose Prey", 0))
    local mbite = (wn + 57 * R("Mongoose Bite")) * arm * iff(truthy(R("Mongoose Bite", "avail")), 1, 0) * yab
      * (1 + iff(truthy(T("Lacerating Strikes")), 0.4, 0))
    local lac = 319 * R("Lacerate") * Mt.land_y * (1 + Mt.crit)
    local wing = 50 * R("Wing Clip") * arm * yab
    local rmana = 1 - 0.3 * T("Resourcefulness", 0)
    local ent = { mk("Raptor Strike", "cd", raptor, 0.001, { fixed_ct = true, cd = 6, cost = 100 * rmana }),
      mk("Mongoose Bite", "rate", mbite, 1.5, { fixed_ct = true, rate = mongoose_rate, cost = 65 * rmana }),
      mk("Lacerate", "dot", lac, 1.5, { fixed_ct = true, dur = 21, cost = 80 * rmana }) }
    -- Strider Kick shares a cooldown with Aimed Shot and Multi-Shot (Dec 4 hotfix); this melee rotation casts neither
    if truthy(T("Strider Kick")) then
      ent[#ent + 1] = mk("Strider Kick", "cd", strider, 1.5, { fixed_ct = true, cd = 8, cost_lv = 0.0581 * 1342 * M.lin() * rmana })
    end
    if n == 1 and truthy(R("Immolation Trap", "avail")) then
      ent[#ent + 1] = mk("Immolation Trap", "cd", 690 * R("Immolation Trap") * (1 + 0.15 * T("Clever Traps", 0)) * (M.spell_mult(t, hit, crit)), 1.5,
        { fixed_ct = true, cd = 30, cost = 245 * rmana })
    end
    if n > 1 then
      ent[#ent + 1] = mk("Explosive Trap", "cd", (236 + 330) * R("Explosive Trap") * 4 * (1 + 0.15 * T("Clever Traps", 0)) * (M.spell_mult(t, hit, crit)),
        1.5, { fixed_ct = true, cd = 30, cost = 520 * rmana })
    end
    ent[#ent + 1] = mk("Wing Clip", "fill", wing, 1.5, { fixed_ct = true, cost = 80 * rmana })
    local ent2 = {}
    for _, e in ipairs(ent) do if e.dmg > 0 then ent2[#ent2 + 1] = e end end
    v, share = M.rot_mana(key, s, ent2, 1.0)
    local a, b = Py.od(), Py.od()
    for k_, v_ in Py.items(mb) do Py.set(a, k_, v_ * gen) end
    for k_, v_ in Py.items(share) do Py.set(b, k_, v_ * gen) end
    br = merged(a, b)
    total = (mb["Melee swings"] + v) * gen
  end
  -- ----- pet: a Cat -----
  if pet and M.LV >= 10 then
    local pap = 0.10 * max(rap, map_)
    local pcrit = crit + 0.02 * T("Ferocity", 0)
    local P = M.Melee.new(t, hit, 0, pcrit)
    local pm, pcs = P:white()
    local frenzy = 0.30 * (1 - exp(-0.2 * T("Frenzy", 0) * pcs * 8 / 2.0))   -- 20% a rank: +30% speed for 8 s after a crit
    local white = (1.8 * M.LV + pap / 14 * 2.0) / 2.0 * (1 + frenzy) * pm * arm
    local bite_rate, claw_rate = 1 / 10, (10 - 35 / 10) / 25
    local special = (bite_rate * 90 + claw_rate * 51) * M.lin() * P:yellow(2.0) * arm
    local pmult = 1 + 0.10 + 0.25 + 0.03 * T("Unleashed Fury", 0) + 0.01 * T("Focused Fire", 0)
      + iff(truthy(T("Bestial Wrath")), 0.5 * M.up(18, 120), 0)
    local pdps = (white + special) * pmult
    Py.set(br, "Pet", pdps); total = total + pdps
  end
  return total, br
end

M.hunter = M.with_fight(hunter)
M.FN.Hunter = M.hunter
M.STATS.Hunter = hunter_stats
