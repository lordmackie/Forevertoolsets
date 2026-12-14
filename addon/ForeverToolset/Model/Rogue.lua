-- Forever Toolset model: Rogue damage (port of rogue() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, K = M.R, M.K
local max, min = math.max, math.min

-- sum(d.values()) of an ordered dict, in insertion order (CPython's compensated sum)
local function vsum(d)
  local xs = {}
  for _, v in Py.items(d) do xs[#xs + 1] = v end
  return Py.sum(xs)
end

-- The Rogue's stats step (see M.stats): no self-buffs; attack power, melee crit (Malice, Hack and Slash), hit (Precision)
local function rogue_stats(key, buffs)
  local s = M.char(key); local T = M.Tget(s.tal); local mh = s.g.mh
  return s, { ap = M.attack_power(s),
    mcrit = M.melee_crit(s, T("Malice", 0) + iff(T("Hack and Slash") == 5 and (mh.type == "Dagger" or mh.type == "Fist Weapon"), 5, 0)),
    hit = s.hit + T("Precision", 0), reads = M.MELEE_READS }
end

local function rogue(key, tname, _snd, expose)
  if _snd == nil then _snd = true end
  expose = expose or false
  local t = M.TGT[tname]; local n = t.n
  local s, v = rogue_stats(key); local tal = s.tal; local g = s.g; local T = M.Tget(tal)
  local mh, oh = g.mh, g.oh
  local has_oh = oh ~= nil
  if not oh then oh = { dps = 0.0, speed = 1e9, type = "None", twohand = false } end
  local ap = v.ap
  local dagger = mh.type == "Dagger"
  local crit = v.mcrit
  local hit = v.hit
  local Mt = M.Melee.new(t, hit, s.expertise + T("Weapon Expertise", 0), crit, g.oh ~= nil)
  local hs5 = T("Hack and Slash") == 5
  -- Expose Armor kept up (our own debuff, 5 points, 30 s): its armor, averaged over the fight (about 5 s to apply)
  local ea_red = 0.0
  if expose then ea_red = 2250 * R("Expose Armor") * (1 + 0.25 * T("Improved Expose Armor", 0)) * max(0.0, 1 - 5 / M.FIGHT) end
  local arm = M.armor_mult(Py.copy(t, { armor = max(0.0, t.armor - ea_red) }),
    0.03 * T("Serrated Blades", 0) + iff(hs5 and mh.type == "Mace", 0.15, 0))
  local hs_extra = iff(hs5 and (mh.type == "Axe" or mh.type == "Sword"), 0.05, 0.0)
  local snd_on = R("Slice and Dice", "avail") > 0 and _snd
  local haste = (1 + s.haste / 100) * iff(snd_on, 1.30, 1.0)
  local bf = iff(truthy(T("Blade Flurry")), M.up(15, 120), 0)
  local haste_bf = haste * (1 + 0.2 * bf)
  local oh_mult = 0.5 * (1 + 0.25 * T("Dual Wield Specialization", 0))
  local sw_mh = mh.dps * mh.speed + ap / 14 * mh.speed
  local sw_oh = iff(has_oh, (oh.dps * oh.speed + ap / 14 * oh.speed) * oh_mult, 0.0)
  local wm, cshare = Mt:white()
  local white = (haste_bf / mh.speed * sw_mh + haste_bf / oh.speed * sw_oh) * wm * arm
  local br = Py.od()
  Py.set(br, "Melee swings", white)
  local norm = iff(dagger, 1.7, 2.4)
  local wn = mh.dps * mh.speed + ap / 14 * norm
  local wn_oh = iff(has_oh, oh.dps * oh.speed + ap / 14 * 1.7, 0.0)
  local lethal = 2 + 0.1 * T("Lethality", 0)
  -- ---- energy ----
  local energy = 10.0
  local shank_cd = 10 - 0.4 * T("Flash of Steel", 0)
  local shank_gain = iff(M.LV >= 44, 25, 15) + 3 * T("Flash of Steel", 0) - 5
  local has_shank = R("Shank", "avail") > 0
  if not has_shank then shank_cd = 1e9 end
  energy = energy + shank_gain / shank_cd
  if truthy(T("Adrenaline Rush")) then energy = energy + 10 * M.up(15, 300) end
  Py.set(br, "Shank", 0.5 * wn_oh * arm * Mt:yellow(2.0) / shank_cd)      -- oh is always set here (a placeholder when empty)
  local bk = 0.2 * T("Boot Knife", 0)
  local cp_shank = 2 * bk / shank_cd
  energy = energy + 10 * bk / shank_cd
  -- builder (best damage per energy among what the build has)
  local opp = 0.04 * T("Opportunity", 0)
  local builders = {}
  builders[#builders + 1] = { "Sinister Strike", (wn + 68 * R("Sinister Strike")) * arm * (1 + 0.1 * T("Aggression", 0)) * Mt:yellow(lethal),
    45 - 2.5 * T("Efficient Strikes", 0), 1, Mt.crit }
  if dagger and truthy(R("Backstab", "avail")) then
    local c_bs = Mt.crit + 0.10 * T("Puncturing Wounds", 0)
    builders[#builders + 1] = { "Backstab", (1.5 * wn + 150 * R("Backstab")) * arm * (1 + opp) * Mt:yellow(lethal, c_bs), 60,
      1 + 0.15 * T("Puncturing Wounds", 0), c_bs }
  end
  if truthy(T("Mutilate")) and has_oh then
    local c_mu = Mt.crit + 0.05 * T("Puncturing Wounds", 0)
    local mu = 88 * R("Mutilate", nil, nil, true)
    builders[#builders + 1] = { "Mutilate", ((1.0 * wn + mu) + (1.0 * wn_oh + mu)) * arm * (1 + 0.5 + opp) * Mt:yellow(lethal, c_mu), 60, 2, c_mu }
  end
  if truthy(T("Hemorrhage")) then
    builders[#builders + 1] = { "Hemorrhage", iff(dagger, 2.1, 1.45) * wn * arm * Mt:yellow(lethal), 35, 1, Mt.crit }
  end
  local sf = T("Seal Fate", 0) / 3
  local gs_rate = iff(truthy(T("Ghostly Strike")), 1 / 20, 0)
  local gs_dmg = iff(dagger, 1.8, 1.25) * wn * arm * Mt:yellow(lethal)
  local evis = (1065 * R("Eviscerate") + 0.15 * ap) * (1 + 0.2 * T("Coup de Grace", 0) / 3 + 0.1 * T("Aggression", 0)) * Mt:yellow(2.0) * arm
  local evis_cost = 35 - 15 * T("Flawless Execution", 0)
  local ruth = 0.2 * T("Ruthlessness", 0)
  local cp_per_fin = 5 - ruth
  local refund = 25 * min(1, 0.2 * 5) * T("Relentless Strikes", 0) / 5
  local snd_dur = 21 * (1 + 0.15 * T("Improved Slice and Dice", 0))
  local snd_energy = (25 - refund) / snd_dur * b2n(snd_on); local snd_cp = cp_per_fin / snd_dur * b2n(snd_on)
  local cp_prem = iff(truthy(T("Premeditation")), 2 / 120, 0)
  local pm, ph = M.spell_mult(t, hit, crit)
  local venom_up = iff(truthy(T("Venom")), min(1, 6 / shank_cd), 0)
  local p_chance = iff(M.LV >= 20, 0.20 + 0.02 * T("Improved Poisons", 0) + 0.20 * venom_up, 0.0)
  local venom = 0.30 * venom_up
  local ip_base = 0.0
  do
    local ps = {}
    for _, ld in ipairs({ { 20, 18 }, { 28, 28 }, { 36, 40 }, { 44, 61 }, { 52, 85 }, { 60, 106 } }) do
      if M.LV >= ld[1] then ps[#ps + 1] = ld[2] end
    end
    if #ps > 0 then ip_base = ps[1]; for i = 2, #ps do if ps[i] > ip_base then ip_base = ps[i] end end end
  end
  local ip_hit = ip_base + 0.01 * ap
  local p_mult = (1 + 0.04 * T("Vile Poisons", 0) + venom) * pm
  -- Deadly Poison on the off hand (ranks.json), Instant Poison on the main hand, kept where it does more
  local dp_on = has_oh and K("Deadly Poison") and p_chance > 0
  local dp_chance = p_chance + 0.10
  local dp_tick = (124 * R("Deadly Poison") + 0.009 * ap) / 12
  local oh_land = haste_bf / oh.speed * Mt.land_w
  local bf_w = iff(n > 1, bf, 0)
  local dm_cost = 25 - refund
  local dm_b, dm_p
  if M.LV >= 60 then dm_b, dm_p = 156, 245 elseif M.LV >= 56 then dm_b, dm_p = 138, 217
  elseif M.LV >= 48 then dm_b, dm_p = 98, 158 else dm_b, dm_p = 63, 102 end
  local coup = 1 + 0.2 * T("Coup de Grace", 0) / 3
  local rup_dur = 16.0
  local rup_base = (551.2 * R("Rupture") + 0.24 * ap) * Mt.land_y * b2n(K("Rupture")); local rup_add = 0.1 * T("Serrated Blades", 0)
  local gar_base = (654 * R("Garrote") + 0.18 * ap) * Mt.land_y * b2n(K("Garrote")); local gar_add = opp
  local gar_rate = iff(truthy(gs_rate), gs_rate + 1 / M.FIGHT, 1 / M.FIGHT) * b2n(K("Garrote"))
  local gar_cp = 1 + T("Initiative", 0) / 3

  local function solve1(bname, bdmg, bcost, bcp, bcrit, rup)
    local hemo = iff(bname == "Hemorrhage", 0.4, 0.0)
    local bcp_eff = bcp + sf * bcrit
    local ea = iff(expose, 1 / 30, 0.0)
    local e_left = energy - snd_energy - gs_rate * 40 - gar_rate * 50 - rup * (25 - refund) - ea * (25 - refund)
    local cp_free = cp_shank + gs_rate + cp_prem - snd_cp + gar_rate * gar_cp * Mt.land_y - rup * cp_per_fin - ea * cp_per_fin
    local fc = evis_cost - refund
    local out = Py.od()
    local dms = { 0.0 }
    if truthy(T("Death Mark")) then dms = {}; for i = 0, 20 do dms[#dms + 1] = i / 200 end end
    if truthy(T("Death Mark")) then
      local dm_top = (e_left + cp_free / bcp_eff * bcost) / (dm_cost + cp_per_fin / bcp_eff * bcost)
      if 0 < dm_top and dm_top < 0.1 then dms[#dms + 1] = dm_top end
    end
    for _, dm in ipairs(dms) do
      local per_ev = fc + cp_per_fin / bcp_eff * bcost
      local k = (e_left - dm * dm_cost - (dm * cp_per_fin - cp_free) / bcp_eff * bcost) / per_ev
      if not (k < -1e-9) then                          -- Python: if k < -1e-9: continue (not enough Energy)
        k = max(0.0, k)
        local b = max(0.0, ((k + dm) * cp_per_fin - cp_free) / bcp_eff)
        local parts = Py.od()
        Py.set(parts, bname, b * bdmg); Py.set(parts, "Eviscerate", k * evis)
        if truthy(gs_rate) then Py.set(parts, "Ghostly Strike", gs_rate * gs_dmg) end
        local bleed = 0.0
        if truthy(rup) then Py.set(parts, "Rupture", rup * rup_base * (1 + rup_add + hemo)); bleed = bleed + parts["Rupture"] end
        if truthy(gar_rate) then Py.set(parts, "Garrote", gar_rate * gar_base * (1 + gar_add + hemo)); bleed = bleed + parts["Garrote"] end
        local mut_oh = iff(bname == "Mutilate", b, 0.0)
        local hits = (haste_bf / mh.speed + haste_bf / oh.speed) * Mt.land_w + (b + gs_rate + 1 / shank_cd + gar_rate + rup + mut_oh) * Mt.land_y
        if truthy(hs_extra) then
          local mh_land = haste_bf / mh.speed * Mt.land_w + (b + gs_rate + gar_rate + rup + k + dm) * Mt.land_y
          Py.set(parts, "Hack and Slash (extra attacks)", hs_extra * mh_land * sw_mh * wm * arm)
          hits = hits + hs_extra * mh_land * Mt.land_w
        end
        local ip = hits * p_chance * ip_hit * p_mult
        Py.set(parts, "Instant Poison", ip)
        if dp_on then
          local a = (oh_land + (1 / shank_cd + mut_oh) * Mt.land_y) * dp_chance * ph
          local q = 1 - math.exp(-12 * a)
          local m = 1 / a - 12 * (1 - q) / q
          local xs = {}
          for j = 1, 5 do xs[#xs + 1] = q ^ j * max(0.0, 1 - j * m / M.FIGHT) end
          local stacks = Py.sum(xs)
          local dp = dp_tick * stacks * p_mult / ph
          local ip2 = (hits - oh_land - (1 / shank_cd + mut_oh) * Mt.land_y) * p_chance * ip_hit * p_mult
          if (1 + bf_w) * ip2 + dp > (1 + bf_w) * ip then
            Py.set(parts, "Instant Poison", ip2)
            Py.set(parts, "Deadly Poison", dp)
          end
        end
        if truthy(dm) then
          local other = br["Melee swings"] + br["Shank"] + vsum(parts) + bleed
          local cap = ((dm_b + dm_p * 5) + 0.04 * 5 * ap) * (1 + crit) * coup * 1.5
          Py.set(parts, "Death Mark", dm * min(0.12 * 5 * coup * 6 * other, cap))
        end
        if Py.len(out) == 0 or vsum(parts) > vsum(out) then out = parts end
      end
    end
    return out
  end
  local function solve(bname, bdmg, bcost, bcp, bcrit)
    local best_ = Py.od()
    local rups = { 0.0 }
    if K("Rupture") then rups = {}; for i = 0, 4 do rups[#rups + 1] = i / 4 / rup_dur end end
    for _, rup in ipairs(rups) do
      local o = solve1(bname, bdmg, bcost, bcp, bcrit, rup)
      if Py.len(o) > 0 and (Py.len(best_) == 0 or vsum(o) > vsum(best_)) then best_ = o end
    end
    return best_
  end
  local best
  for _, bl in ipairs(builders) do
    local parts = solve(bl[1], bl[2], bl[3], bl[4], bl[5])
    if Py.len(parts) > 0 and (best == nil or vsum(parts) > vsum(best)) then best = parts end
  end
  if best == nil then                                    -- Slice and Dice unaffordable: try without it
    if expose then return -1.0, Py.od() end
    if _snd then return M.rogue(key, tname, false) end
    return vsum(br), br
  end
  for k_, v_ in Py.items(best) do Py.set(br, k_, v_) end
  local tot = vsum(br)
  if n > 1 then
    local direct = tot - Py.get(br, "Rupture", 0) - Py.get(br, "Garrote", 0) - Py.get(br, "Deadly Poison", 0)
    if truthy(bf) then Py.set(br, "Blade Flurry (second target)", bf * direct) end
    tot = tot + bf * direct
  end
  if _snd and snd_on and not expose then
    local a0, a1 = M.rogue(key, tname, false)
    if a0 > tot then tot, br = a0, a1 end
  end
  if not expose and n == 1 and M.ROGUE_EA_OPTION and truthy(R("Expose Armor", "avail")) then
    local a0, a1 = M.rogue(key, tname, _snd, true)
    if a0 > tot then
      return a0, M.show_gain(a1, a0, a0 - tot, "Expose Armor (armor removed)")
    end
  end
  return tot, br
end

M.rogue = M.with_fight(rogue)
M.FN.Rogue = M.rogue
M.STATS.Rogue = rogue_stats
