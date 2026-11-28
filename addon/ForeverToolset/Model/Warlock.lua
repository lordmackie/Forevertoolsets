-- Forever Toolset model: Warlock damage (port of warlock() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, K, mk = M.R, M.K, M.mk
local max = math.max

-- Python dict(share, **{k: v}): a new ordered dict with k set (an existing k keeps its place)
local function with(share, k, v)
  local o = Py.od(share)
  Py.set(o, k, v)
  return o
end

-- The Warlock's stats step (see M.stats): Demonic Knowledge (it needs the demon out: not Unbuffed); hit (Suppression),
-- spell power for Shadow and Fire (sp: Fire for Destruction, Shadow otherwise), spell crit. Stamina: Life Tap's health
local function warlock_stats(key, buffs)
  if buffs == nil then buffs = true end
  local s = M.char(key); local T = M.Tget(s.tal)
  local hit = s.hit + T("Suppression", 0)
  local dk = iff(buffs and T("Demonic Knowledge") == 3, 60, 0)
  local sp_s, sp_f = M.spell_power(s, "shadow") + dk, M.spell_power(s, "fire") + dk
  return s, { hit = hit, dk = dk, sp_s = sp_s, sp_f = sp_f, sp = iff(key == "destruction-warlock", sp_f, sp_s), scrit = M.spell_crit(s),
    reads = M.cat(M.CASTER_READS, { "stamina" }) }
end

local function warlock(key, tname)
  local t = M.TGT[tname]; local n = t.n
  local s, v = warlock_stats(key); local tal = s.tal; local T = M.Tget(tal)
  local haste = 1 + s.haste / 100
  local hit = v.hit
  local dk = v.dk
  local sp_s, sp_f = v.sp_s, v.sp_f
  local c = v.scrit
  local demo = key == "demonology-warlock"; local destro = key == "destruction-warlock"
  local soul_link = iff(truthy(T("Soul Link")), 0.03, 0)
  local sacrifice = truthy(T("Demonic Sacrifice"))          -- Imp sacrificed: +15% Shadow (Demonic Pact keeps the Succubus out)
  local sh = 1 + 0.02 * T("Shadow Mastery", 0) + iff(sacrifice, 0.15, 0) + 0.02 * T("Master Demonologist", 0) + soul_link
  local fi = 1 + soul_link + iff(destro, 0.04 * T("Shadow and Flame", 0), 0)
  -- Curse of the Elements on a single target (cast once, 5 min): +4/6/8/10% Magic damage taken at levels 20/30/40/50
  local coe = 0.0
  if n == 1 and M.WL_COE and K("Curse of the Elements") then
    local ps = {}
    for _, lp in ipairs({ { 20, 0.04 }, { 30, 0.06 }, { 40, 0.08 }, { 50, 0.10 } }) do
      if M.LV >= lp[1] then ps[#ps + 1] = lp[2] end
    end
    if #ps == 0 then ps = { 0.0 } end
    coe = ps[1]
    for i = 2, #ps do if ps[i] > coe then coe = ps[i] end end
  end
  sh, fi = sh * (1 + coe), fi * (1 + coe)
  local coe_ent = {}
  if truthy(coe) then
    coe_ent = { mk("Curse of the Elements", "rate", 0.0, 1.5, { rate = 1 / M.FIGHT, lo = 1 / M.FIGHT, cost = 200, always = true }) }
  end
  local function coe_line(share_, v_)
    if truthy(coe) and v_ > 0 then
      return M.show_gain(share_, v_, v_ * coe / (1 + coe),
        "Curse of the Elements (+" .. string.format("%.0f", coe * 100) .. "% Magic damage taken)")
    end
    return share_
  end
  local destr = 0.033 * T("Agonizing Flames", 0)
  local ruin = 1.5 + 0.5 * 0.2 * T("Ruin", 0)
  local sh_c = c + 0.01 * T("Malevolence", 0)
  local pand = 1.5 + 0.5 * T("Pandemic", 0) / 3
  local sb_ct = 3.0 - 0.1 * T("Bane", 0)
  local isb = 0
  if truthy(T("Improved Shadow Bolt")) then isb = 0.04 * T("Improved Shadow Bolt", 0) * (1 - (1 - sh_c) ^ 4) end
  local sb = (277.5 * R("Shadow Bolt") + 0.857 * sp_s) * (sh + destr + isb) * (M.spell_mult(t, hit, sh_c, ruin))
  local sb_dr = { "warlock", "Shadow Bolt", 277.5, 0.857 * sp_s, (sh + destr + isb) * (M.spell_mult(t, hit, sh_c, ruin)), M.LV }
  local corr = (438 * R("Corruption") * (1 + 0.02 * T("Improved Corruption", 0)) + 1.0 * sp_s) * sh * (M.spell_mult(t, hit, sh_c, pand))
  local corr_ct = 2.0 - 0.4 * T("Improved Corruption", 0)
  local boa = (552 * R("Bane of Agony") * (1 + 0.05 * T("Improved Bane of Agony", 0)) + 1.0 * sp_s) * sh * (M.spell_mult(t, hit, sh_c, pand))
  local bod = (1742 * R("Bane of Doom") + 2.0 * sp_s) * b2n(R("Bane of Doom") > 0) * sh * (M.spell_mult(t, hit, sh_c, pand))
  -- Bane of Agony or Bane of Doom: the single-target rotation runs with each and keeps the higher total DPS (Agony
  -- takes a 1.5 s cast every 24 s, Doom one every 60 s; that time comes out of the filler). Agony on a tie.
  local banes = { mk("Bane of Agony", "dot", boa, 1.5, { dur = 24 }) }
  if R("Bane of Doom") > 0 then banes[#banes + 1] = mk("Bane of Doom", "cd", bod, 1.5, { cd = 60 }) end
  -- Succubus for every spec (Imp below level 20)
  local succ = K("Summon Succubus")
  local pet_name = iff(succ, "Succubus", "Imp")
  local pet = iff(succ, 70, 25) * M.lin(1.5) * b2n(not sacrifice or truthy(T("Demonic Pact")))
    * (1 + 0.02 * T("Unholy Power", 0) + iff(succ, 0.03 * T("Improved Sayaad", 0), 0) + soul_link) + iff(truthy(dk), dk * 0.1, 0)
  local coil = (472 * R("Death Coil") + 0.214 * sp_s) * b2n(R("Death Coil") > 0) * sh
    * (M.spell_mult(t, hit, sh_c, iff(truthy(T("Pandemic")), pand, 1.5)))

  local function drain_heals(bane)
    -- Soul Siphon: 4% per rank for each of Corruption, Siphon Life and Bane of Agony on the target
    local ss_eff = 1
    if n == 1 then ss_eff = b2n(K("Corruption")) + b2n(truthy(T("Siphon Life"))) + b2n(bane.name == "Bane of Agony") end
    local soul_siphon = 0.04 * T("Soul Siphon", 0) * ss_eff
    local drain = (51 * 5 * R("Drain Life") + 0.5 * sp_s) * b2n(R("Drain Life") > 0) * (sh + 0.067 * T("Improved Drains", 0) + soul_siphon)
      * select(2, M.spell_mult(t, hit, 0))
    return soul_siphon, Py.concat({ mk("Drain Life", "fill", drain, 5.0, { cost = 300, heal = drain }),
      mk("Death Coil", "cd", coil, 1.5, { cd = 120, cost = 600, heal = coil }) }, coe_ent)
  end
  local im_ct = 2.0 - 0.1 * T("Bane", 0)
  local imm = ((169.5 * R("Immolate") * (1 + 0.1 * T("Aftermath", 0)) + 0.2 * sp_f) * (fi + destr) * (M.spell_mult(t, hit, c, ruin))
    + (275 * R("Immolate") + 0.65 * sp_f) * (fi + destr) * (M.spell_mult(t, hit, c, ruin)))
  local cm = M.cost_mult(key, T)
  local petk = "Demon pet (" .. pet_name .. ")"
  -- the single-target rotation with this bane: damage per second without the pet, breakdown
  local function single(bane)
    local soul_siphon, heals = drain_heals(bane)
    if key == "affliction-warlock" then
      local sl = (410 * R("Siphon Life", nil, nil, true) + 0.5 * sp_s) * b2n(truthy(T("Siphon Life")) or truthy(R("Siphon Life", "avail")))
        * sh * (M.spell_mult(t, hit, sh_c, pand))
      local dots = Py.concat({ mk("Corruption", "dot", corr, corr_ct, { dur = 18 }), bane, mk("Siphon Life", "dot", sl, 1.5, { dur = 30, heal = 410 }),
        mk("Immolate", "dot", imm, im_ct, { dur = 15 }) }, heals)
      -- Wrack: 6 s channel; while channeling the DoTs tick twice as fast; Soul Siphon by the DoTs on the target
      local wrack = (6 * (25.2 + 1.75 * max(0, M.LV - 40)) + 1.2 * sp_s) * b2n(truthy(T("Wrack"))) * (sh + soul_siphon)
        * (M.spell_mult(t, hit, sh_c, pand))
      local dot_dps = corr / 18 + iff(bane.name == "Bane of Doom", bod / 60, boa / 24) * iff(bane.name == "Bane of Doom", 0, 1) + sl / 30
      local ent = Py.concat(dots, { mk("Wrack", "fill", wrack + 6 * dot_dps, 6.0) })
      local v1, sh1 = M.rot_mana(key, s, ent, haste, cm)
      local ent2 = Py.concat(dots, { mk("Shadow Bolt", "fill", sb, sb_ct, { dr = sb_dr }) })
      local v2, sh2 = M.rot_mana(key, s, ent2, haste, cm)
      local nf = 0.04 * T("Nightfall", 0) / 2 * (6 / 3)
      local v, share
      if v1 >= v2 then v, share = v1, sh1 else v, share = v2, sh2 end
      v = v + nf * (1 / 3) * sb / 1.0 * 0.5
      return v, share
    end
    if demo then
      local sp_pain = (121 * R("Searing Pain") + 0.428 * sp_f) * (fi + destr + 0.15)
        * (M.spell_mult(t, hit, c + 0.02 * T("Agonizing Flames", 0) * 0, ruin))
      local brand = 0
      if truthy(T("Demonic Brand")) then brand = 6 * ((M.LV - 26) * 1.5 + 15.5 + 0.078 * sp_s) * 1.1 end
      local ent = Py.concat({ mk("Corruption", "dot", corr, corr_ct, { dur = 18 }), bane,
        mk("Searing Pain (Demonic Brand)", "cd", sp_pain + brand, 1.5, { cd = 10 }),
        mk("Immolate", "dot", imm, im_ct, { dur = 15 }), mk("Shadow Bolt", "fill", sb, sb_ct, { dr = sb_dr }) }, heals)
      return M.rot_mana(key, s, ent, haste, cm)
    end
    -- destruction
    local conf = (290 * R("Conflagrate", nil, nil, true) + 0.428 * sp_f) * b2n(truthy(T("Conflagrate")) or truthy(R("Conflagrate", "avail")))
      * (fi + destr) * (M.spell_mult(t, hit, c + 0.0833 * T("Fire and Brimstone", 0), ruin))
    local sburn = (276.5 * R("Shadowburn", nil, nil, true) + 0.428 * sp_s) * b2n(truthy(T("Shadowburn")) or truthy(R("Shadowburn", "avail")))
      * (sh + destr + 0.20) * (M.spell_mult(t, hit, c, ruin))
    local inc = (229.5 * R("Incinerate") * 1.25 + 0.714 * sp_f) * b2n(R("Incinerate") > 0) * (fi + destr) * (M.spell_mult(t, hit, c, ruin))
    local sb_sf = (277.5 * R("Shadow Bolt") + 0.857 * sp_s) * (sh + destr + 0.04 * T("Shadow and Flame", 0) + isb) * (M.spell_mult(t, hit, c, ruin))
    local best
    for _, f in ipairs({ { "Incinerate", inc, 2.5 }, { "Shadow Bolt", sb_sf, sb_ct } }) do
      local ent = Py.concat({ mk("Immolate", "dot", imm, im_ct, { dur = 15 }), bane, mk("Conflagrate", "cd", conf, 1.5, { cd = 10 }),
        mk("Shadowburn", "cd", sburn, 1.5, { cd = 15 }), mk("Corruption", "dot", corr, corr_ct, { dur = 18 }), mk(f[1], "fill", f[2], f[3]) }, heals)
      local v, share = M.rot_mana(key, s, ent, haste, cm)
      if best == nil or v > best[1] then best = { v, share } end
    end
    return best[1], best[2]
  end
  if n == 1 then
    local best
    for _, bane in ipairs(banes) do
      local v, share = single(bane)
      if best == nil or v > best[1] then best = { v, share } end
    end
    return best[1] + pet, with(coe_line(best[2], best[1]), petk, pet)
  end
  local _, heals = drain_heals(nil)
  -- AoE: Hellfire channel (to all 4) vs Rain of Fire; destruction adds Bane of Havoc
  local fi_a = fi - iff(destro, 0.04 * T("Shadow and Flame", 0), 0)
  local hell = (213 * R("Hellfire") * 15 + 0.0714 * 15 * sp_f) * 4 * (fi_a + destr) * (M.spell_mult(t, hit, c, ruin))
  local rof = (223 * R("Rain of Fire", "cost") * 4 + 0.333 * sp_f) * 4 * (fi_a + destr) * (M.spell_mult(t, hit, c, ruin))
  local aoe = { mk("Hellfire", "fill", hell, 15.0, { heal = -213 * R("Hellfire") * 15 }), mk("Rain of Fire", "fill", rof, 8.0) }
  local v, share = M.rot_mana(key, s, Py.concat(Py.concat({ mk("Corruption", "dot", corr, corr_ct, { dur = 18 }) }, aoe), heals), haste, cm)
  if truthy(T("Bane of Havoc")) then
    Py.set(share, "Bane of Havoc", v * 0.15 * 3 / 4)
    v = v * (1 + 0.15 * 3 / 4)
  end
  return v + pet, with(share, petk, pet)
end

M.warlock = M.with_fight(warlock)
M.FN.Warlock = M.warlock
M.STATS.Warlock = warlock_stats
