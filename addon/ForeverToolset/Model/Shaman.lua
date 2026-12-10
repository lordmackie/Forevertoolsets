-- Forever Toolset model: Shaman damage and Enhancement threat (port of shaman() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, K, mk = M.R, M.K, M.mk
local max, min = math.max, math.min

local function with(share, k, v)
  local o = Py.od(share)
  Py.set(o, k, v)
  return o
end

-- sum of the numeric values of an ordered dict, in insertion order
local function nsum(d)
  local xs = {}
  for _, v in Py.items(d) do if type(v) == "number" then xs[#xs + 1] = v end end
  return Py.sum(xs)
end

local TOTEM = { searing = "Searing Totem", flametongue = "Flametongue Totem", magma = "Magma Totem", goa = "Grace of Air Totem",
  wft = "Windfury Totem" }

-- Enhancement's melee stats with one air totem ("goa": Grace of Air) and weapon imbue (rockbiter: Rockbiter Weapon):
-- sets s.agility and returns attack power (Mental Dexterity) and melee crit (Thundering Strikes)
local function shaman_melee(s, base_agi, air, rockbiter)
  local T = M.Tget(s.tal)
  s.agility = base_agi + iff(air == "goa", 89 * R("Grace of Air Totem", "cost"), 0)
  local ap = M.attack_power(s) + 0.333 * T("Mental Dexterity", 0) * s.intellect
  if rockbiter then ap = ap + 686 * R("Rockbiter Weapon") * (1 + 0.2 * T("Elemental Weapons", 0) / 3) end
  return ap, M.melee_crit(s, T("Thundering Strikes", 0))
end

-- The Shaman's stats step (see M.stats and Python's shaman_stats): Mana Spring Totem, Strength of Earth Totem for
-- Enhancement; Ancestral Knowledge; spell hit (Tidal Focus, Maelstrom Weapon), spell power (Mental Quickness; sp: Nature), spell crit. tps given
-- (the sheet): Enhancement's melee stats with Grace of Air once learned, Rockbiter Weapon for threat or before Windfury
local function shaman_stats(key, buffs, tps)
  if buffs == nil then buffs = true end
  local s = M.char(key); local T = M.Tget(s.tal)
  if truthy(T("Ancestral Knowledge")) then s.intellect = s.intellect * (1 + 0.02 * T("Ancestral Knowledge")) end
  if buffs then s.mp5 = s.mp5 + 25 * R("Mana Spring Totem", "cost", "shaman") * (1 + 0.05 * T("Restorative Totems", 0)) end
  local hit = s.hit + T("Tidal Focus", 0) + max(0, 2 * T("Maelstrom Weapon", 0) - 1)   -- Maelstrom Weapon: +1/3/5/7/9% spell hit (Dec 7)
  local sp = M.spell_power(s, "nature") + 0.15 * T("Mental Quickness", 0) * s.intellect
  local sp_f = M.spell_power(s, "fire") + 0.15 * T("Mental Quickness", 0) * s.intellect
  local v = { hit = hit, sp = sp, sp_f = sp_f, scrit = M.spell_crit(s, T("Thundering Strikes", 0)), reads = M.CASTER_READS }
  local enh = key == "enhancement-shaman"
  if buffs and enh then
    s.strength = s.strength + 53 * R("Strength of Earth Totem", "cost") * b2n(R("Strength of Earth Totem", "avail") > 0)
  end
  if tps ~= nil then
    local goa = buffs and enh and R("Grace of Air Totem", "avail") > 0
    local rb = buffs and enh and (tps or not (R("Windfury Weapon", "avail") > 0))
    v.ap, v.mcrit = shaman_melee(s, s.agility, iff(goa, "goa", "none"), rb)
    if enh then v.hit = s.hit; v.reads = M.cat(M.CASTER_READS, M.MELEE_READS) end
  end
  return s, v
end

local function shaman(key, tname, tps)
  tps = tps or false
  local t = M.TGT[tname]; local n = t.n
  local s, v = shaman_stats(key); local tal = s.tal; local T = M.Tget(tal); local g = s.g
  local haste = 1 + s.haste / 100
  local hit = v.hit
  local sp = v.sp
  local sp_f = v.sp_f
  local c = v.scrit
  local cm = 1.5 + 0.5 * 0.2 * T("Elemental Fury", 0)
  local conc = 0.01 * T("Concussion", 0)
  local cof = 0.05 * T("Call of Flame", 0)
  local lo = 0.5 * 0.1 * T("Lightning Overload", 0)
  local lb_ct = 2.5 - 0.5 * T("Elemental Alacrity", 0) / 3
  local lb_c = c + 0.05 * T("Call of Thunder", 0)
  local cot = iff(truthy(T("Call of Thunder")), 0.5, 1.0)                -- Call of Thunder: Bolt and Chain Lightning cost half (Dec 7)
  local lb_cost, cl_cost = M.COST["Lightning Bolt"] * cot, M.COST["Chain Lightning"] * cot
  local lb = (363.5 * R("Lightning Bolt") + 0.714 * sp) * (1 + conc) * (1 + lo) * (M.spell_mult(t, hit, lb_c, cm))
  local lb_dr = { "shaman", "Lightning Bolt", 363.5, 0.714 * sp, (1 + conc) * (1 + lo) * (M.spell_mult(t, hit, lb_c, cm)), M.LV }
  local cl1 = (523.5 * R("Chain Lightning") + 0.714 * sp) * (1 + conc) * (1 + lo) * (M.spell_mult(t, hit, lb_c, cm))
  local shock_cd = 6 - 0.2 * T("Reverberation", 0)
  local es = (531 * R("Earth Shock") + 0.386 * sp) * (1 + conc) * (M.spell_mult(t, hit, c, cm))
  local fs_dur = 12 + 3 * T("Call of Flame", 0)
  local fs = (292 * R("Flame Shock") + 0.214 * sp_f) * (1 + cof) * (M.spell_mult(t, hit, c, cm))
    + (320 * R("Flame Shock") * fs_dur / 12 + 0.1 * sp_f) * (1 + cof) * (M.spell_mult(t, hit, c, cm))
  local searing = M.FIGHT / 2.2 * (47 * R("Searing Totem", "cost") + 0.08 * sp_f) * b2n(R("Searing Totem", "avail") > 0) * (1 + cof)
    * (M.spell_mult(t, hit, c, cm)) / M.FIGHT
  local nova_cd = 10 - 2 * T("Trial by Fire", 0)
  local nova = (245.5 * R("Fire Nova") + 0.214 * sp_f) * (1 + cof + 0.1 * T("Trial by Fire", 0)) * (M.spell_mult(t, hit, c, cm)) * 4
  local mag_dur = 20 + 10 * T("Trial by Fire", 0)
  local magma = (73 * R("Magma Totem", "cost") + 0.033 * sp_f) * mag_dur / 2 * 4 * (1 + cof) * (M.spell_mult(t, hit, c, cm))
  local nova1, magma1 = nova / 4 * b2n(K("Fire Nova")), magma / 4 * b2n(K("Magma Totem"))
  -- Lightning Mastery: 15 s of faster Lightning Bolt and Chain Lightning off cooldown (2 min, Dec 7)
  local lm_u = iff(truthy(T("Lightning Mastery")), M.up(15, 120), 0.0)
  local lm_ent = {}
  local lm_entry
  if truthy(lm_u) then
    local lb_lm_ct, cl_lm_ct = max(lb_ct - 0.5, 1.5), max(lb_ct, 1.5)
    lm_entry = function(cl_dmg)
      if cl_dmg / cl_lm_ct > lb / lb_lm_ct then
        return mk("Chain Lightning (Lightning Mastery)", "rate", cl_dmg, cl_lm_ct, { rate = lm_u * haste / cl_lm_ct, cost = cl_cost })
      end
      return mk("Lightning Bolt (Lightning Mastery)", "rate", lb, lb_lm_ct, { rate = lm_u * haste / lb_lm_ct, cost = lb_cost })
    end
  end
  if key ~= "enhancement-shaman" then
    if n == 1 then
      if truthy(lm_u) then lm_ent = { lm_entry(cl1) } end
      local ent = Py.concat({ mk("Flame Shock", "dot", fs, 1.5, { dur = max(fs_dur, shock_cd) }), mk("Earth Shock", "cd", es, 1.5, { cd = shock_cd * 2 }),
        mk("Fire Nova", "cd", nova1, 1.5, { cd = nova_cd }), mk("Chain Lightning", "cd", cl1, lb_ct, { cd = 6, cost = cl_cost }),
        mk("Lightning Bolt", "fill", lb, lb_ct, { dr = lb_dr, cost = lb_cost }) }, lm_ent)
      -- fire totem: Searing Totem, or Magma Totem on the one target - whichever does more
      local v, share = M.rot_mana(key, s, ent, haste, M.cost_mult(key, T), 170 / 55)
      v, share = v + searing, with(share, "Searing Totem", searing)
      local v2, share2 = M.rot_mana(key, s, Py.concat(ent, { mk("Magma Totem", "dot", magma1, 1.5, { dur = mag_dur }) }), haste, M.cost_mult(key, T))
      if v >= v2 then return v, share end
      return v2, share2
    end
    local cl = cl1 * (1 + 0.7 + 0.49)
    local ent = { mk("Magma Totem", "dot", magma, 1.5, { dur = mag_dur }), mk("Fire Nova", "cd", nova, 1.5, { cd = nova_cd }),
      mk("Chain Lightning", "cd", cl, lb_ct, { cd = 6, cost = cl_cost }), mk("Lightning Bolt", "fill", lb, lb_ct, { dr = lb_dr, cost = lb_cost }) }
    if truthy(lm_u) then ent[#ent + 1] = lm_entry(cl) end
    return M.rot_mana(key, s, ent, haste, M.cost_mult(key, T))
  end
  -- ---- Enhancement: the best legal totem combination for each fight ----
  local base_agi = s.agility                              -- Strength of Earth Totem: in shaman_stats
  local best
  local function has_t(k) return k == "none" or R(TOTEM[k], "avail") > 0 end
  local combos = {}
  for _, fa in ipairs({ { "searing", "goa" }, { "searing", "wft" }, { "flametongue", "goa" }, { "magma", "goa" }, { "magma", "wft" },
    { "searing", "none" }, { "flametongue", "none" }, { "magma", "none" }, { "none", "none" } }) do
    if has_t(fa[1]) and has_t(fa[2]) then combos[#combos + 1] = fa end
  end
  local wf_on = R("Windfury Weapon", "avail") > 0
  for _, fa in ipairs(combos) do
    for _, use_nova in ipairs({ false, true }) do
      local fire, air = fa[1], fa[2]
      local ap, mcrit = shaman_melee(s, base_agi, air, tps or not wf_on)
      local w = g.mh; local spd = w.speed
      local Mt = M.Melee.new(t, s.hit, s.expertise, mcrit)
      local arm = M.armor_mult(t)
      local wm, csh = Mt:white()
      local hz = haste * (1 + 0.3 * M.up(25, 180) * T("Rage of the Farseer", 0))
      if truthy(T("Flurry")) then hz = hz * (1 + 0.06 * T("Flurry") * (1 - (1 - csh) ^ 3)) end
      local swing = w.dps * spd + ap / 14 * spd
      local swings = hz / spd
      local br = Py.od()
      Py.set(br, "Melee swings", swings * swing * wm * arm)
      local wf_ap = 433 * R("Windfury Weapon", "cost") * (1 + 0.133 * T("Elemental Weapons", 0))
      local wf_rate = iff(tps or not wf_on, 0.0, swings * Mt.land_w * 0.2)
      Py.set(br, "Windfury Weapon", wf_rate * 2 * (w.dps * spd + (ap + wf_ap) / 14 * spd) * wm * arm)
      local wn = w.dps * spd + ap / 14 * 3.3
      if truthy(T("Stormstrike")) then Py.set(br, "Stormstrike", wn * arm * Mt:yellow() / 8) end
      local mh_hits = (swings + iff(truthy(T("Stormstrike")), 1 / 8, 0)) * Mt.land_w
      local r_
      if air == "wft" then
        r_ = min(mh_hits * 0.2, 1 / 3)
        Py.set(br, "Windfury Totem", r_ * (w.dps * spd + (ap + 246 * R("Windfury Totem", "cost")) / 14 * spd) * wm * arm)
      end
      if fire == "flametongue" then
        local all_hits = mh_hits + wf_rate * 2 * Mt.land_w
        Py.set(br, "Flametongue Totem", all_hits * (1363 / 25 * R("Flametongue Totem", "cost") + 0.1 * sp_f) * (M.spell_mult(t, hit, c, cm)))
      end
      local ss_bonus = iff(truthy(T("Stormstrike")), 0.2, 0)
      Py.set(br, "Earth Shock", (531 * R("Earth Shock") + 0.386 * sp) * b2n(K("Earth Shock")) * (1 + conc + ss_bonus)
        * (M.spell_mult(t, hit, c, cm)) / shock_cd)
      local hits = swings * Mt.land_w + wf_rate * 2 * Mt.land_w
      if truthy(T("Maelstrom Weapon")) then
        local stacks = hits * spd * (5 + T("Maelstrom Weapon")) / 60
        -- free, instant Bolt at 5 stacks: +3/6/9/12/15% a stack by rank (Dec 7), so +15% x rank, added to Concussion
        local lb_mw = (363.5 * R("Lightning Bolt") + 0.714 * sp) * (1 + conc + 0.15 * T("Maelstrom Weapon")) * (1 + lo) * (M.spell_mult(t, hit, lb_c, cm))
        Py.set(br, "Lightning Bolt (Maelstrom)", stacks / 5 * lb_mw)
      end
      local fire_dps
      if fire == "searing" then fire_dps = searing
      elseif fire == "magma" then fire_dps = iff(n > 1, magma, magma1) / mag_dur
      else fire_dps = 0 end
      local fm
      if fire == "searing" then fm = 170 / 55 elseif fire == "magma" then fm = 650 / mag_dur
      elseif fire == "flametongue" then fm = 275 / 300 else fm = 0 end
      local fire_mps = fm * iff(fire ~= "none", fire ~= "none" and R(TOTEM[fire] or "", "cost") or 0, 0)
      local fkey = Py.capitalize(fire) .. " Totem"
      if truthy(fire_dps) then Py.set(br, fkey, fire_dps) end
      local mana_part = br["Earth Shock"] + Py.get(br, "Stormstrike", 0) + fire_dps
      local mps = 450 * R("Earth Shock", "cost") * (1 - 0.45 * T("Shamanistic Focus", 0)) / shock_cd
        + iff(truthy(T("Stormstrike")), 0.08 * 1240 * M.lin() / 8, 0) + fire_mps
      local nova_t = iff(n > 1, nova, nova1) * b2n(use_nova)
      mana_part = mana_part + nova_t / nova_cd * b2n(K("Fire Nova"))
      mps = mps + 375 * R("Fire Nova", "cost") / nova_cd * b2n(K("Fire Nova")) * b2n(use_nova)
      local limited, note = M.mana_limit(key, s, mana_part, mps, haste)
      local tot = nsum(br) - br["Earth Shock"] - Py.get(br, "Stormstrike", 0) - fire_dps + limited + 0
      local f_ = iff(mana_part > 0, mana_part > 0 and limited / mana_part or 0, 0.0)
      local bd = Py.od(br)
      for _, k_ in ipairs({ "Earth Shock", "Stormstrike", fkey }) do
        if bd[k_] ~= nil then bd[k_] = bd[k_] * f_ end
      end
      if K("Fire Nova") and use_nova then Py.set(bd, "Fire Nova", nova_t / nova_cd * f_) end
      local totems = fire .. " + " .. air
      if tps then
        -- Threat: Rockbiter Weapon with Spirit Weapons x1.3 and 72 threat per second of weapon speed on every landed
        -- main-hand hit; Earth Shock 2 x damage; totem damage is the totem's threat, not the shaman's
        local Sw = iff(truthy(T("Spirit Weapons")), 1.3, 1.0)
        local frac = iff(mana_part > 0, mana_part > 0 and limited / mana_part or 0, 0)
        local th = Py.od()
        for k_, v_ in Py.items(br) do
          if k_ == "Melee swings" or k_ == "Windfury Totem" or k_ == "Flametongue Totem" or k_ == "Lightning Bolt (Maelstrom)" then Py.set(th, k_, v_) end
        end
        Py.set(th, "Earth Shock", 2 * br["Earth Shock"] * frac)
        if br["Stormstrike"] ~= nil then Py.set(th, "Stormstrike", br["Stormstrike"] * frac) end
        Py.set(th, "Rockbiter Weapon", (mh_hits + iff(air == "wft", air == "wft" and r_ * Mt.land_w or 0, 0)) * 72 * R("Rockbiter Weapon") * spd)
        local th2 = Py.od()
        for k_, v_ in Py.items(th) do Py.set(th2, k_, v_ * Sw) end
        Py.set(th2, "totems", totems)
        local tt = nsum(th2)
        if best == nil or tt > best[1] then
          best = { tt, th2 }; M.TANK_DMG[tname] = { tot, with(bd, "totems", totems) }
        end
      else
        Py.set(bd, "totems", totems); Py.set(bd, "mana", note)
        if best == nil or tot > best[1] then best = { tot, bd } end
      end
    end
  end
  return best[1], best[2]
end

M.shaman = M.with_fight(shaman)
M.FN.Shaman = M.shaman
M.STATS.Shaman = shaman_stats
