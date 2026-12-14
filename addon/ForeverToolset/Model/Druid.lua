-- Forever Toolset model: Druid damage and Bear threat (port of druid() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, K, mk = M.R, M.K, M.mk
local max, min = math.max, math.min

local function vsum(d)
  local xs = {}
  for _, v in Py.items(d) do xs[#xs + 1] = v end
  return Py.sum(xs)
end

-- True if this Druid rotation is cast in caster or Moonkin form (Cat Form comes at level 20, Bear Form at 10)
function M.druid_caster(key)
  return key == "balance-druid" or key == "restoration-druid" or (key == "feral-dps-druid" and M.LV < 20) or (key == "feral-tank-druid" and M.LV < 10)
end

-- The Bear tank's defense skill (5 x level + gear defense) and dodge in percent against a mob of your level: see
-- model.py's bear_defense.
local function bear_defense(s, T, bear_form)
  local dodge = (M.BASE_DODGE.Druid + s.agility / M.agi_per_pct("Druid") + s.dodge + 0.04 * s.defense
    + 2 * T("Feral Swiftness", 0) + iff(bear_form, 2 * T("Natural Reaction", 0), 0))
  return { defense = 5 * M.LV + s.defense, dodge = dodge }
end

-- The Druid's stats step (see M.stats and Python's druid_stats): Mark of the Wild; Heart of the Wild. Caster rotations:
-- hit (Nature's Reach), spell power (sp: Arcane), spell crit (Nature's Majesty, Moonkin Form; its +10% damage is in druid(); neither for a Cat that shifts out, RESHIFT). Cat and Bear: their form's
-- attack power (Predatory Strikes), melee crit (Sharpened Claws, Leader of the Pack, Nature's Majesty).
-- buffs false: no Mark of the Wild and no form, and Living Spirit. Bear tank: defense skill and dodge against a mob
-- of your level (no boss term; druid takes it off), both columns; Natural Reaction in Bear Form only.
local function druid_stats(key, buffs)
  if buffs == nil then buffs = true end
  local s = M.char(key)
  if buffs then M.mark_of_the_wild(s) end                                       -- Mark of the Wild (self)
  local T = M.Tget(s.tal)
  if truthy(T("Heart of the Wild")) then s.intellect = s.intellect * (1 + 0.02 * T("Heart of the Wild")) end
  if not buffs then s.spirit = s.spirit * (1 + 0.05 * T("Living Spirit", 0)) end      -- the DPS models leave it out
  if M.druid_caster(key) then
    return s, { hit = s.hit + 2 * T("Nature's Reach", 0), sp_a = M.spell_power(s, "arcane"), sp_n = M.spell_power(s, "nature"),
      sp = M.spell_power(s, "arcane"), scrit = M.spell_crit(s, 2 * T("Nature's Majesty", 0) + iff(buffs and truthy(T("Moonkin Form")) and not M.RESHIFT[1], 3, 0)),
      reads = M.CASTER_READS }
  end
  if not buffs then
    local v = { mcrit = M.melee_crit(s, 2 * T("Nature's Majesty", 0)) }
    if key == "feral-tank-druid" then
      local d = bear_defense(s, T, false)
      v.defense = d.defense; v.dodge = d.dodge
    end
    return s, v
  end
  local ps = 0.5 * M.LV * T("Predatory Strikes", 0)
  local v = { ps = ps, mcrit = M.melee_crit(s, 3 * T("Sharpened Claws", 0) + iff(truthy(T("Leader of the Pack")), 3, 0) + 2 * T("Nature's Majesty", 0)),
    hit = s.hit }
  if key ~= "feral-tank-druid" then
    v.ap = 2 * s.strength + s.agility + 40 + 12 + s.feral_attack_power + s.attack_power + ps
    v.reads = M.cat(M.MELEE_READS, { "feral_ap" })
    if truthy(T("Shifting Power")) then v.reads = M.cat(v.reads, { "intellect", "mp5", "mana" }) end
  else
    v.ap = 2 * s.strength - 20 + 210 * M.lin() + s.feral_attack_power + s.attack_power + ps
    local d = bear_defense(s, T, true)
    v.defense = d.defense; v.dodge = d.dodge
    v.reads = M.cat(M.MELEE_READS, { "feral_ap", "defense", "dodge" })
  end
  return s, v
end

local function druid(key, tname, tps)
  tps = tps or false
  local t = M.TGT[tname]; local n = t.n
  local s, v = druid_stats(key)
  local tal = s.tal; local T = M.Tget(tal); local g = s.g
  local haste = 1 + s.haste / 100
  local nat = 0.02 * T("Naturalist", 0)
  local genesis = 0.02 * T("Genesis", 0)
  if M.druid_caster(key) then
    local hit = v.hit
    local sp_a, sp_n = v.sp_a, v.sp_n
    local c = v.scrit
    -- Moonkin Form: +10% Arcane and Nature damage (Nov 25 notes; replaces Moonfury). Not for a Cat that shifts out to
    -- cast (RESHIFT): it casts in caster form, and only the Cat Form shift back is charged.
    local mk_ = iff(truthy(T("Moonkin Form")) and not M.RESHIFT[1], 0.10, 0.0)
    local cm = 1.5 + 0.5 * 0.2 * T("Vengeance", 0)
    local mult = 1 + nat + mk_
    local ecl = T("Eclipse", 0)
    local c_w = c + ({ 0.0, 0.07, 0.13, 0.20 })[ecl + 1]      -- Eclipse: Wrath crit at all times (Nov 25 notes)
    local sf_ct = 3.5 - 0.1 * T("Starlight Wrath", 0)         -- Starlight Wrath also cuts Starfire's cast (Nov 25 notes)
    local sm = (M.spell_mult(t, hit, c, cm))
    local sf = (553.5 * R("Starfire") + 1.0 * sp_a) * mult * sm
    local sf_dr = { "druid", "Starfire", 553.5, 1.0 * sp_a, mult * sm, M.LV }
    local w_ct = 2.0 - 0.1 * T("Starlight Wrath", 0)
    local sm_w = (M.spell_mult(t, hit, c_w, cm))
    local wr = (97 * R("Wrath") + 0.571 * sp_n) * mult * sm_w
    local wr_dr = { "druid", "Wrath", 97, 0.571 * sp_n, mult * sm_w, M.LV }
    local mf_dur = 12 + 3 * T("Nature's Splendor", 0)
    local ms = 0.05 * T("Moon and Stars", 0)                  -- Moon and Stars: +5/10% Moonfire damage and crit (Wowhead Forever trait values)
    local sm_ms = (M.spell_mult(t, hit, c + ms, cm))
    local moon = (146.5 * R("Moonfire") + 0.15 * sp_a) * (mult + ms) * sm_ms
      + (240 * R("Moonfire") * mf_dur / 12 + 0.13 * mf_dur / 12 * sp_a) * (mult + genesis + ms) * sm_ms
    local is_dur = 12 + 2 * T("Nature's Splendor", 0)
    local ins = (186 * R("Insect Swarm", nil, nil, true) * is_dur / 12 + 0.76 * sp_n) * (mult + genesis) * sm
    local cmul = M.cost_mult(key, T)
    local shift = {}
    if M.RESHIFT[1] and truthy(R("Cat Form", "avail")) then      -- going back to Cat Form costs 55% of base mana
      local sc = 0.55 * M.BASE_MANA["Druid"] * M.lin() * (1 - 0.1 * T("Natural Shapeshifter", 0))
      shift = { mk("Cat Form (shift back)", "rate", 0.0, 1.5, { rate = 1 / M.FIGHT, lo = 1 / M.FIGHT, cost_lv = sc / cmul, always = true, fixed_ct = true }) }
    end
    if n == 1 then
      local ent = Py.concat(shift, { mk("Moonfire", "dot", moon, 1.5, { dur = mf_dur }) })
      if truthy(T("Insect Swarm")) then ent[#ent + 1] = mk("Insect Swarm", "dot", ins, 1.5, { dur = is_dur }) end
      -- Filler: Starfire, Wrath, or with Eclipse Wrath + 2 Starfire (each Starfire 0.17/0.33/0.50 s faster), whichever
      -- does the most damage per second. Nature's Grace: 10% cast speed times the chosen filler's crit chance.
      local ngt = iff(truthy(T("Nature's Grace")), 0.1, 0.0)
      local opts = { { sf / sf_ct * (1 + ngt * c), mk("Starfire", "fill", sf, sf_ct, { dr = sf_dr }), c },
                     { wr / w_ct * (1 + ngt * c_w), mk("Wrath", "fill", wr, w_ct, { dr = wr_dr }), c_w } }
      if ecl ~= 0 and truthy(R("Starfire", "avail")) then
        local cyc = { wr + 2 * sf, w_ct + 2 * (sf_ct - ({ 0.0, 0.17, 0.33, 0.50 })[ecl + 1]) }
        local c_cyc = (c_w + 2 * c) / 3
        opts[#opts + 1] = { cyc[1] / cyc[2] * (1 + ngt * c_cyc), mk("Wrath + 2 Starfire (Eclipse)", "fill", cyc[1], cyc[2]), c_cyc }
      end
      local best = opts[1]
      for i = 2, #opts do
        if opts[i][1] > best[1] then best = opts[i] end
      end
      ent[#ent + 1] = best[2]
      return M.rot_mana(key, s, ent, haste * (1 + ngt * best[3]), cmul)
    end
    local hur = (134 * R("Hurricane") * 10 + 0.0329 * 10 * sp_n) * 4 * (mult + genesis) * sm   -- Genesis: Nov 25 fix
    local ent = Py.concat(shift, { mk("Moonfire x4", "dot", 4 * moon, 6.0, { dur = mf_dur }), mk("Hurricane", "fill", hur, 10.0),
      mk("Wrath", "fill", wr, w_ct, { dr = wr_dr }) })
    if truthy(T("Insect Swarm")) then table.insert(ent, #shift + 2, mk("Insect Swarm x4", "dot", 4 * ins, 6.0, { dur = is_dur })) end
    return M.rot_mana(key, s, ent, haste, M.cost_mult(key, T))
  end
  -- ---- feral ----
  local w = g.mh
  local ps = v.ps
  local crit = v.mcrit
  local cm_ab = 2 + 0.1 * T("Natural Instinct", 0)
  local rt = 0.03 * T("Rend and Tear", 0)
  local sfury = 0.05 * T("Savage Fury", 0)
  local bear = key == "feral-tank-druid"
  local Mt = M.Melee.new(t, s.hit, s.expertise, crit, false, bear)
  -- Cat Form on a single target keeps Faerie Fire up (40 s): its armor, averaged over the fight
  local ff_red = 0.0
  if not bear and n == 1 and M.DRUID_FF and truthy(R("Faerie Fire", "avail")) then ff_red = 505 * R("Faerie Fire") * max(0.0, 1 - 2 / M.FIGHT) end
  local arm = M.armor_mult(Py.copy(t, { armor = max(0.0, t.armor - ff_red) }))
  local arm0 = M.armor_mult(t)
  local wm, csh = Mt:white()
  local ym = Mt:yellow(cm_ab)
  if not bear then
    local ap = v.ap
    local nd = w.dps * 1.0 + ap / 14 * 1.0          -- Forever: cat auto attack = weapon DPS at 1.0 s
    local br = Py.od()
    Py.set(br, "Melee swings", haste / 1.0 * nd * wm * arm * (1 + nat))
    local energy = 10.0
    if truthy(T("Shifting Power")) then
      local mana = M.BASE_MANA.Druid * M.lin() + 15 * s.intellect + s.mp5 / 5 * M.FIGHT
      local cost = 0.55 * M.BASE_MANA.Druid * M.lin() * (1 - 0.1 * T("Natural Shapeshifter", 0))
      energy = energy + 40 * min(M.FIGHT / 8, mana / cost) / M.FIGHT
    end
    local land, c = Mt.land_y, Mt.crit
    local cmult = 1 + c * (cm_ab - 1)
    local function att(cost) return cost * (land + 0.2 * (1 - land)) end
    local bf = 0.5 * T("Blood Frenzy", 0)
    local cp_b = land * (1 + c * bf)
    local shred_cost = 60 - 6 * T("Shredding Attacks", 0)
    local claw_cost = 45 - T("Ferocity", 0)
    local rake_cost = 40 - T("Ferocity", 0)
    local extra = iff(truthy(T("Predatory Discipline")), 40, 0)
    local function variant(use_rip, use_rake, e)
      local rtx = iff(truthy(use_rip) or truthy(use_rake), rt, 0)
      local shred = (2.0 * nd + 80 * R("Shred")) * b2n(R("Shred", "avail") > 0) * arm * (1 + nat + sfury + rtx) * ym
      local claw = (1.4 * nd + 115 * R("Claw")) * arm * (1 + nat + sfury + rtx) * ym
      local bname, bdmg, bcost
      if shred / shred_cost > claw / claw_cost then bname, bdmg, bcost = "Shred", shred, shred_cost
      else bname, bdmg, bcost = "Claw", claw, claw_cost end
      local rip_l = (1071 * R("Rip") + 0.274 * ap) * b2n(R("Rip", "avail") > 0) * (1 + nat + genesis + rtx) * cmult
      local rake_l = ((76 * R("Rake") + 0.065 * ap) * arm * (1 + nat + sfury + rtx) * cmult
        + (126 * R("Rake") + 0.195 * ap) * (1 + nat + sfury + genesis + rtx) * cmult) * b2n(R("Rake", "avail") > 0)
      local fbite = (1007 * R("Ferocious Bite") + 0.185 * ap + 3.3 * R("Ferocious Bite") * extra) * b2n(R("Ferocious Bite", "avail") > 0)
        * arm * (1 + nat + rtx) * ym
      local nb_land = 5 / cp_b
      local d, parts = 0.0, Py.od()
      if truthy(use_rake) then
        local saved = (1 + c * bf) / cp_b
        local need = (att(rake_cost) / land - saved * att(bcost)) / 9
        local u = iff(need > 0, need > 0 and min(1.0, e / need) or 1.0, 1.0)
        e = e - u * need; d = d + u * (rake_l - saved * bdmg) / 9; Py.set(parts, "Rake", u * rake_l / 9)
      end
      if truthy(use_rip) then
        local need = (att(30) / land + nb_land * att(bcost)) / 12
        local u = min(1.0, e / need)
        e = e - u * need; d = d + u * (rip_l + nb_land * bdmg) / 12; Py.set(parts, "Rip", u * rip_l / 12)
      end
      if e < 1e-9 then e = 0.0 end
      if fbite > 0 then
        local k = e / (5 * land / cp_b * att(bcost) + att(35))
        d = d + k * (5 * land / cp_b * bdmg + fbite); Py.set(parts, "Ferocious Bite", k * fbite)
      else
        d = d + e / att(bcost) * bdmg
      end
      Py.set(parts, bname, d - vsum(parts))
      return { d, parts, bname, bcost, shred, bdmg }
    end
    -- Omen of Clarity: 2 procs/min at 1.0 s, 10 s cooldown; each proc makes the next builder free
    local best
    for _, use_rip in ipairs({ 0, 1 }) do
      for _, use_rake in ipairs({ 0, 1 }) do
        local e = energy
        local occ
        for _ = 1, 3 do
          local r0 = variant(use_rip, use_rake, e)
          local rolls = haste * Mt.land_w + land * e / 40
          occ = 1 / (10 + 1 / (rolls * 2 / 60))
          e = energy + occ * r0[4]
        end
        local r0 = variant(use_rip, use_rake, e)
        if best == nil or r0[1] > best[1][1] then best = { r0, use_rip, use_rake, occ } end
      end
    end
    local r0, occ = best[1], best[4]
    local parts, bname, shred_v, bdmg_v = r0[2], r0[3], r0[5], r0[6]
    for k_, v_ in Py.items(parts) do Py.set(br, k_, v_) end
    if bname ~= "Shred" and shred_v > bdmg_v and occ > 0 then
      Py.set(br, bname, Py.get(br, bname, 0.0) - occ * bdmg_v)
      Py.set(br, "Shred (Clearcasting)", occ * shred_v)
    end
    local tot = vsum(br)
    if truthy(ff_red) then
      local bleed = Py.get(br, "Rip", 0.0) + Py.get(br, "Rake", 0.0) * 0.6
      local gain = (tot - bleed) * (1 - arm0 / arm)
      br = M.show_gain(br, tot, gain, "Faerie Fire (armor removed)")
    end
    return tot, br
  end
  local ap = v.ap
  local nd = w.dps * 2.5 + ap / 14 * 2.5                  -- Forever: bear swing = weapon DPS at 2.5 s
  local swings = haste / 2.5
  local land, c = Mt.land_y, Mt.crit
  local cmult = 1 + c * (cm_ab - 1)
  local function att(cost) return cost * (land + 0.2 * (1 - land)) end
  local white_hit = nd * wm * arm * (1 + nat)
  local rage_sw = 4.5 * 2.5 * (Mt.land_w + csh)
  local in_swings = iff(tname == "boss", 1, 4) / 2.0
  -- the attack table from the sheet's defense skill and dodge (bear_defense); rage from the hits taken: see model.py
  local tb = M.tank_hits(t, v.defense, v.dodge, 0.0, 0.0)
  local rage = M.rage_taken(t, tname, tb)
  local dodge = tb.dodge
  rage = rage + in_swings * dodge * 5 * T("Natural Reaction", 0) / 5
  rage = rage + 20 / 60 * R("Enrage", "avail")
  local bf_rage = 5 * T("Blood Frenzy", 0) / 2
  rage = rage + (swings * Mt.land_w * 0 + swings * csh * bf_rage)
  local ferocity = T("Ferocity", 0)
  local maul = (nd + 128 * R("Maul")) * arm * (1 + nat + sfury + rt) * ym
  local pbite = (nd + 77 * R("Primal Bite", nil, nil, true)) * arm * (1 + nat + rt) * ym * b2n(T("Primal Bite"))
  local lac_on = b2n(T("Lacerate"))
  local lac_hit = 1.0 * nd * arm * lac_on * (1 + nat + rt) * land * cmult
  local lac_bleed = 75 * R("Lacerate", nil, nil, true) * 5 * lac_on * (1 + nat + genesis + rt) * land * cmult
  local swipe = (83 * R("Swipe") + 0.03 * ap) * b2n(R("Swipe", "avail") > 0) * min(n, 3) * arm
    * (1 + nat + sfury + 0.1 * T("Feral Instinct", 0) + rt) * ym
  local items = {
    { name = "Primal Bite", dmg = pbite, k = 2.1, flat = 0, cost = att(20 - ferocity), cap = 1 / 6, gcd = 1.5 },
    { name = "Lacerate (keeping 5 stacks)", dmg = lac_hit + lac_bleed, k = 0, flat = 1.5 * lac_hit + 2.3 * lac_bleed, cost = att(15), cap = 1 / 15, gcd = 1.5 },
    { name = "Lacerate (extra casts)", dmg = lac_hit, k = 1.5, flat = 0, cost = att(15), cap = 1 / 1.5, gcd = 1.5 },
    { name = "Swipe", dmg = swipe, k = 1.75, flat = 0, cost = att(20 - ferocity), cap = 1 / 1.5, gcd = 1.5 },
    { name = "Maul", dmg = maul - white_hit, k = 1.2, flat = 0.2 * white_hit, cost = att(15 - ferocity) + rage_sw, cap = swings, gcd = 0.0 },
  }
  if tps then
    items[#items + 1] = { name = "Faerie Fire", dmg = 0.0, k = 0, flat = 2 * M.LV * land * b2n(R("Faerie Fire", "avail") > 0), cost = 0.0,
      cap = 1 / 6, gcd = 1.0 }
  end
  local form = 2.15
  for _, it in ipairs(items) do
    if tps then it.val = (it.dmg * it.k + it.flat) * form else it.val = it.dmg end
  end
  rage = rage + swings * rage_sw
  local r = M.lp_alloc(items, rage)
  if tps then
    local dm = Py.od()
    Py.set(dm, "Melee swings", swings * white_hit)
    for _, it in ipairs(items) do
      if r[it.name] > 1e-9 and it.dmg > 0 then Py.set(dm, it.name, r[it.name] * it.dmg) end
    end
    M.TANK_DMG[tname] = { vsum(dm), dm }
  end
  local out = Py.od()
  Py.set(out, "Melee swings", (swings * white_hit) * iff(tps, form, 1))
  for _, it in ipairs(items) do
    if r[it.name] > 1e-9 then Py.set(out, it.name, r[it.name] * it.val) end
  end
  if tps then
    Py.set(out, "Rage gained (Enrage, Natural Reaction)", 5 * (20 / 60 * b2n(K("Enrage")) + in_swings * dodge * 5 * T("Natural Reaction", 0) / 5) * form
      + 5 * swings * csh * bf_rage)
  end
  return vsum(out), out
end

M.druid = M.with_fight(druid)
M.FN.Druid = M.druid
M.STATS.Druid = druid_stats
