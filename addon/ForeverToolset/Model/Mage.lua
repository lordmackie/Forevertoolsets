-- Forever Toolset model: Mage damage (port of mage() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff, psum = Py.truthy, Py.b, Py.iff, Py.sum
local R, K, mk, lv_cost = M.R, M.K, M.mk, M.lv_cost
local min, max = math.min, math.max

-- The Mage's stats step (see M.stats): Arcane Intellect; Arcane Mind; hit (Precision), spell crit (Arcane Instability),
-- spell power by school (sp: the spec's own school). ab_stack: one Arcane Blast stack kept up (a rotation option)
local function mage_stats(key, buffs, ab_stack)
  if buffs == nil then buffs = true end
  local s = M.char(key)
  if buffs then s.intellect = s.intellect + 31 * R("Arcane Intellect", nil, "mage") end   -- Arcane Intellect (self)
  local T = M.Tget(s.tal)
  if truthy(T("Arcane Mind")) then s.intellect = s.intellect * (1 + 0.02 * T("Arcane Mind")) end
  if ab_stack then s.spell_damage = s.spell_damage + 0.12 * s.intellect end
  local hit = s.hit + 2 * T("Precision", 0)
  local c0 = M.spell_crit(s, T("Arcane Instability", 0))
  local sp_f, sp_fr, sp_a = M.spell_power(s, "fire"), M.spell_power(s, "frost"), M.spell_power(s, "arcane")
  local sp = sp_f
  if key == "frost-mage" then sp = sp_fr elseif key == "arcane-mage" then sp = sp_a end
  return s, { hit = hit, scrit = c0, sp_f = sp_f, sp_fr = sp_fr, sp_a = sp_a, sp = sp, reads = M.CASTER_READS }
end

local function mage(key, tname, ab_stack, ice_barrier)
  local t = M.TGT[tname]; local n = t.n
  local s, v = mage_stats(key, true, ab_stack)
  local tal = s.tal; local T = M.Tget(tal)
  local hit = v.hit
  local haste = 1 + s.haste / 100
  local c0 = v.scrit
  local gen = 1 + 0.01 * T("Arcane Instability", 0) + iff(truthy(T("Arcane Power")), 0.30 * M.up(15, 180), 0)
  local sp_f, sp_fr, sp_a = v.sp_f, v.sp_fr, v.sp_a
  local fire_c = c0 + 0.02 * T("Critical Mass", 0)
  local ign = 0.08 * T("Ignite", 0)
  local fire_mult = gen + iff(T("Improved Scorch") == 3, 0.15, 0) + iff(truthy(T("Fire Power")), 0.04 * T("Fire Power", 0) * 0.75, 0)
  local ice_cm = 1.5 + 0.5 * 0.2 * T("Ice Shards", 0) * 1.0

  local function fire_hit(base, coef, crit, cm, sp, mult)
    cm = cm or 1.5; sp = sp or sp_f
    local m, p = M.spell_mult(t, hit, crit, cm)
    local dmg = (base + coef * sp) * iff(truthy(mult), mult, fire_mult)
    return dmg * m + dmg * p * min(crit, 1) * cm * ign
  end

  local function nova_shatter(filler_dps, fb_ct, fc_in_cmult)
    if not M.NOVA_SHATTER or M.MODE ~= "elite" or not truthy(R("Frost Nova", "avail")) then return {} end
    local cd = 25 - 2 * T("Improved Frost Nova", 0)
    local frz_c = c0 + 0.5 * T("Shatter", 0) / 3
    local disc = iff(fc_in_cmult, 1.0, 1 - 0.05 * T("Frost Channeling", 0))
    local nova = (75.6 * R("Frost Nova") + 0.043 * sp_fr) * gen * (M.spell_mult(t, hit, c0, ice_cm))
    local opts = {}
    if K("Ice Lance") then
      local il = (152 * R("Ice Lance") + 0.143 * sp_fr) * 4 * gen * (M.spell_mult(t, hit, frz_c + 0.02 * T("Incineration", 0), ice_cm))
      opts[#opts + 1] = { "Frost Nova + Ice Lance (Shatter)", nova + il, 3.0, lv_cost({ { "Frost Nova", 145, 1 }, { "Ice Lance", 160, 1 } }) * disc }
    end
    if K("Frostbolt") then
      local fbf = (488 * R("Frostbolt") + 0.814 * sp_fr) * gen * (M.spell_mult(t, hit, frz_c, ice_cm))
      opts[#opts + 1] = { "Frost Nova + Frostbolt (Shatter)", nova + fbf, 1.5 + fb_ct, lv_cost({ { "Frost Nova", 145, 1 }, { "Frostbolt", 290, 1 } }) * disc }
    end
    if #opts == 0 then return {} end
    local o = Py.maxby(opts, function(o) return o[2] - filler_dps * o[3] end)
    return { mk(o[1], "cd", o[2], o[3], { fixed_ct = true, cd = cd, cost_lv = o[4] }) }
  end

  local ent = {}
  if key == "fire-mage" then
    if n == 1 then
      local fb_ct = 3.5 - 0.1 * T("Accelerant", 0)
      local fb = fire_hit(495 * R("Fireball"), 1.0, fire_c) * b2n(R("Fireball") > 0) + fire_hit(60 * R("Fireball"), 0, fire_c)
      local ffb_c = fire_c
      local ffb = (fire_hit(308.5 * R("Frostfire Bolt"), 0.814, ffb_c, ice_cm, max(sp_f, sp_fr)) + fire_hit(57 * R("Frostfire Bolt"), 0, ffb_c, ice_cm))
        * b2n(R("Frostfire Bolt") > 0)
      local fname, fill, fill_ct, fill_c
      if fb / fb_ct >= ffb / (3.0 - 0.1 * T("Accelerant", 0)) then fname, fill, fill_ct, fill_c = "Fireball", fb, fb_ct, fire_c
      else fname, fill, fill_ct, fill_c = "Frostfire Bolt", ffb, 3.0 - 0.1 * T("Accelerant", 0), ffb_c end
      local blast_cd = 8 - T("Improved Fire Blast", 0)
      local blast_c = fire_c + 0.02 * T("Incineration", 0)
      local blast = fire_hit(453 * R("Fire Blast"), 0.428, blast_c) * b2n(R("Fire Blast") > 0)
      local pyro = (fire_hit(610.5 * R("Pyroblast"), 1.0, fire_c) + fire_hit(212 * R("Pyroblast"), 0, fire_c)) * b2n(R("Pyroblast") > 0)
      local scorch = fire_hit(185 * R("Scorch"), 0.428, fire_c + 0.02 * T("Incineration", 0)) * b2n(R("Scorch") > 0)
      local sc_rate = iff(truthy(T("Improved Scorch")) and truthy(scorch), (5 + M.FIGHT / 30) / M.FIGHT, 0.0)
      -- (Python also iterates fill/Pyroblast rates 30 times here for a breakdown it then discards; nothing below uses it)
      local hu = iff(truthy(T("Heating Up")), 1 / 3, 0)
      local mb = 0.1 * T("Missile Barrage", 0) * b2n(K("Arcane Missiles")) * M.FIRE_MB_PROCS
      local am_fast = (1065 * R("Arcane Missiles") + 1.0 * sp_a) * gen * (M.spell_mult(t, hit, c0))
      local pfrac, mfrac = {}, {}
      local function pk(nm, dmg, ct, cost, stacks, mbp, kw)
        mbp = mbp or 0.0; kw = kw or {}
        local tot_ = dmg + stacks * hu * pyro + mbp * am_fast
        pfrac[nm] = iff(tot_ > 0, stacks * hu * pyro / tot_, 0.0)
        mfrac[nm] = iff(tot_ > 0, mbp * am_fast / tot_, 0.0)
        local mode = kw.mode or "fill"
        local args = { cost_lv = lv_cost({ { nm, cost, 1 }, { "Pyroblast", 440, stacks * hu } }), fixed_ct = false }
        for k, v in pairs(kw) do if k ~= "mode" then args[k] = v end end
        return mk(nm, mode, tot_, ct + stacks * hu * 1.5 + mbp * 2.5, args)
      end
      ent = { pk("Fire Blast", blast, 1.5, 340, 1 + blast_c, nil, { mode = "cd", cd = blast_cd }),
        pk("Scorch (Improved Scorch upkeep)", scorch, 1.5, 150, fire_c, nil, { mode = "rate", rate = sc_rate }),
        pk(fname, fill, fill_ct, M.COST[fname], fill_c, mb), pk("Scorch", scorch, 1.5, 150, fire_c) }
      if ab_stack then
        local ab1 = (249 * R("Arcane Blast") + 0.428 * sp_a) * gen * (M.spell_mult(t, hit, c0 + 0.02 * T("Incineration", 0)))
        local e_ = pk("Arcane Blast (1 stack upkeep)", ab1, 1.5, 0, 0, 2 * mb, { mode = "rate", rate = 1 / 18 })
        e_.cost_lv = M.COST["Arcane Blast"] * M.lin(); e_.lo = 1 / 18
        ent[#ent + 1] = e_
      end
      local v, share = M.rot_mana(key, s, ent, haste, M.cost_mult(key, T, fire_c))
      local bd = Py.od()
      for nm_, v_ in Py.items(share) do
        local f_, m_ = pfrac[nm_] or 0.0, mfrac[nm_] or 0.0
        Py.set(bd, nm_, Py.get(bd, nm_, 0) + v_ * (1 - f_ - m_))
        if f_ > 0 then Py.set(bd, "Pyroblast (Heating Up)", Py.get(bd, "Pyroblast (Heating Up)", 0) + v_ * f_) end
        if m_ > 0 then Py.set(bd, "Arcane Missiles (Missile Barrage)", Py.get(bd, "Arcane Missiles (Missile Barrage)", 0) + v_ * m_) end
      end
      if truthy(T("Combustion")) then
        v = v + 3 * 0.5 * fill / M.FIGHT; Py.set(bd, "Combustion", 3 * 0.5 * fill / M.FIGHT)
      end
      if M.FIRE_AB_OPTION and not ab_stack and K("Arcane Blast") then
        local v2, bd2 = M.mage(key, tname, true)
        if v2 > v then return v2, bd2 end
      end
      return v, bd
    end
    local bw = fire_hit(504.5 * 4 * R("Blast Wave", nil, nil, true), 0.136 * 4, fire_c, nil, nil, gen)
      * b2n(truthy(T("Blast Wave")) or truthy(R("Blast Wave", "avail")))
    local fs = fire_hit(426 * R("Flamestrike") * 4, 0.176 * 4, fire_c + 0.05 * T("Improved Flamestrike", 0), nil, nil, gen)
      + fire_hit(332 * R("Flamestrike") * 4, 0.11 * 4, fire_c + 0.05 * T("Improved Flamestrike", 0), nil, nil, gen)
    local ae = (248.5 * R("Arcane Explosion") * 4 + 0.143 * 4 * sp_a) * gen * (M.spell_mult(t, hit, c0))
    ent = { mk("Blast Wave", "cd", bw, 1.5, { cd = 45 }), mk("Flamestrike", "dot", fs, 3.0, { dur = 8 }), mk("Arcane Explosion", "fill", ae, 1.5) }
  elseif key == "frost-mage" then
    local fc = c0
    local m_fb = M.spell_mult(t, hit, fc, ice_cm)
    local fb_ct = 3.0 - 0.1 * T("Improved Frostbolt", 0)
    local fb = (488 * R("Frostbolt") + 0.814 * sp_fr) * gen * m_fb
    local fof = 2 * 0.075 * T("Fingers of Frost", 0)
    local m_frozen = M.spell_mult(t, hit, fc + 0.5 * T("Shatter", 0) / 3, ice_cm)
    local il_frozen = (152 * R("Ice Lance") + 0.143 * sp_fr) * 4 * gen * m_frozen * b2n(R("Ice Lance") > 0)
    local fb_frozen = (488 * R("Frostbolt") + 0.814 * sp_fr) * gen * m_frozen
    local am = (1065 * R("Arcane Missiles") + 1.0 * sp_a) * gen * (M.spell_mult(t, hit, c0))
    local ib = iff(ice_barrier, 1 + 0.15 + 0.05 * 0.5, 1.0)
    fb, il_frozen, fb_frozen = fb * ib, il_frozen * ib, fb_frozen * ib
    local ib_ent = {}
    if ice_barrier then ib_ent = { mk("Ice Barrier (kept up)", "rate", 0.0, 1.5, { rate = 1 / 60, lo = 1 / 60, cost = 480, always = true }) } end
    if n == 1 then
      local charges = fof + 2 * 0.05 * T("Frostbite", 0)
      local cyc_t = fb_ct / haste; local cyc_d = fb
      local il_use = min(charges / 2, (cyc_t) / 8) * b2n(R("Ice Lance") > 0)
      cyc_t = cyc_t + il_use * 1.5 / haste; cyc_d = cyc_d + (il_use * (il_frozen) + (charges - il_use) * (fb_frozen - fb))
      local mb = 0.1 * T("Missile Barrage", 0)
      cyc_t = cyc_t + mb * 2.5 / haste; cyc_d = cyc_d + mb * am
      local cyc = mk("Frostbolt cycle", "fill", cyc_d, cyc_t * haste, { cost_lv = lv_cost({ { "Frostbolt", 290, 1 }, { "Ice Lance", 160, il_use } }) })
      ent = Py.concat({ cyc, mk("Fireball", "fill", fire_hit(495 * R("Fireball"), 1.0, c0, nil, sp_f, gen), 3.5) }, ib_ent)
      if truthy(R("Cone of Cold", "avail")) and truthy(T("Winter's Chill")) then
        local wc = min(5.0, (1 + il_use) * 0.2 * T("Winter's Chill") / (cyc_t) * 10)
        local coc1 = (347.5 * R("Cone of Cold") + (0.135 + 0.07 * wc) * sp_fr) * (1 + 0.2 * wc) * (gen + 0.117 * T("Improved Cone of Cold", 0))
          * (M.spell_mult(t, hit, fc, ice_cm)) * ib
        ent[#ent + 1] = mk("Cone of Cold (Winter's Chill)", "cd", coc1, 1.5, { cd = 10 })
      end
      local v, share = M.rot_mana(key, s, Py.concat(ent, nova_shatter(cyc_d / cyc_t, fb_ct, true)), haste, M.cost_mult(key, T))
      if truthy(T("Ice Barrier")) and not ice_barrier and truthy(R("Ice Barrier", "avail", nil, true)) then
        local v2, sh2 = M.mage(key, tname, ab_stack, true)
        if v2 > v then return v2, M.show_gain(sh2, v2, v2 - v, "Ice Barrier (kept up, +15% Frost damage)") end
      end
      return v, share
    end
    local coc_base = (347.5 * R("Cone of Cold") * 4 + 0.135 * 4 * sp_fr)
      * (gen + 0.0035 * 100 * T("Improved Cone of Cold", 0) / 3 * 0.35 * 0 + 0.117 * T("Improved Cone of Cold", 0)) * ib
    local coc = coc_base * (M.spell_mult(t, hit, fc, ice_cm))
    local bliz = (148 * R("Blizzard") * 8 * 4 + 0.333 * 4 * sp_fr) * gen * (M.spell_mult(t, hit, fc, ice_cm)) * ib
    local ae = (248.5 * R("Arcane Explosion") * 4 + 0.143 * 4 * sp_a) * gen * (M.spell_mult(t, hit, c0))
    ent = Py.concat({ mk("Cone of Cold", "cd", coc, 1.5, { cd = 10 }), mk("Blizzard", "fill", bliz, 8.0) }, ib_ent)
    if ae / 1.5 > bliz / 8 then ent[2] = mk("Arcane Explosion", "fill", ae, 1.5) end
    if M.NOVA_SHATTER and M.MODE == "elite" and truthy(R("Frost Nova", "avail")) and truthy(R("Cone of Cold", "avail")) then
      local nova_cd = 25 - 2 * T("Improved Frost Nova", 0)
      local f_ = min(1.0, 10 / nova_cd)
      local coc_sh = coc_base * (M.spell_mult(t, hit, fc + 0.5 * T("Shatter", 0) / 3, ice_cm))
      ent[1] = mk("Cone of Cold", "cd", coc * (1 - f_) + coc_sh * f_, 1.5, { cd = 10 })
      local nova4 = (75.6 * R("Frost Nova") + 0.043 * sp_fr) * 4 * gen * (M.spell_mult(t, hit, c0, ice_cm)) * ib
      ent[#ent + 1] = mk("Frost Nova (before a shattered Cone of Cold)", "cd", nova4, 1.5, { cd = nova_cd, cost = 145 })
    end
    if truthy(R("Flamestrike", "avail")) then
      ent[#ent + 1] = mk("Flamestrike", "dot", fire_hit(426 * R("Flamestrike") * 4, 0.176 * 4, fire_c, nil, nil, gen)
        + fire_hit(332 * R("Flamestrike") * 4, 0.11 * 4, fire_c, nil, nil, gen), 3.0, { dur = 8 })
    end
    if truthy(T("Ice Barrier")) and not ice_barrier and truthy(R("Ice Barrier", "avail", nil, true)) then
      local v1, s1 = M.rot_mana(key, s, ent, haste, M.cost_mult(key, T, fire_c))
      local v2, s2 = M.mage(key, tname, ab_stack, true)
      if v2 > v1 then return v2, M.show_gain(s2, v2, v2 - v1, "Ice Barrier (kept up, +15% Frost damage)") end
      return v1, s1
    end
  else   -- arcane
    local ac = c0 + 0.02 * T("Arcane Impact", 0)
    local cm_a = 1.5 + 0.5 * 0.2 * T("Arcane Mind", 0)
    local mana = 1200 * M.lin() + 15 * s.intellect
    if n == 1 then
      local aw_ct = 3.5 - 0.1 * T("Accelerant", 0)
      local mb_ab, mb_aw = 0.2 * T("Missile Barrage", 0), 0.1 * T("Missile Barrage", 0)
      local cyc = 18.0
      local pom = 0.0
      local comps = Py.od()
      ent = {}
      local fb_cd = 8 - T("Improved Fire Blast", 0)
      for k = 1, 4 do
        local sp_k = sp_a + 0.12 * k * s.intellect
        local parts = {}
        for i = 0, k - 1 do parts[#parts + 1] = (249 * R("Arcane Blast") + 0.428 * (sp_a + 0.12 * i * s.intellect)) end
        local ab_k = psum(parts) * gen * (M.spell_mult(t, hit, ac + 0.02 * T("Incineration", 0), cm_a))
        local aw = (484 * R("Arcane Wrath") + 1.0 * (sp_k + 0.05 * mana)) * gen * (M.spell_mult(t, hit, ac, cm_a))
        local am = (1065 * R("Arcane Missiles") + 1.0 * sp_k) * gen * (M.spell_mult(t, hit, ac, cm_a))
        local t_ab = k * 1.5 / haste
        local n_aw = iff(K("Arcane Wrath"), min(2.0, (cyc - t_ab) / 6), 0.0)
        local t_aw = n_aw * aw_ct / haste
        local n_fast = k * mb_ab + n_aw * mb_aw
        local t_fast = n_fast * 2.5 / haste
        local rest = cyc - t_ab - t_aw - t_fast
        local n_am = iff(K("Arcane Missiles"), max(0, rest) / (5 / haste), 0.0)
        local d = ab_k + n_aw * aw + n_fast * am + n_am * am
        local nm = "Arcane Blast cycle (" .. k .. " stack" .. iff(k > 1, "s", "") .. ")"
        Py.set(comps, nm, { d, { { "Arcane Blast", ab_k }, { "Arcane Wrath", n_aw * aw }, { "Arcane Missiles (Missile Barrage)", n_fast * am }, { "Arcane Missiles", n_am * am } } })
        ent[#ent + 1] = mk(nm, "fill", d * b2n(R("Arcane Blast") > 0), cyc, { fixed_ct = true,
          cost_lv = M.COST["Arcane Blast"] * M.lin() * k * (k + 1) / 2 + lv_cost({ { "Arcane Wrath", 395, n_aw }, { "Arcane Missiles", 655, n_am } }) })
        if k == 4 then pom = iff(truthy(T("Presence of Mind")) and K("Arcane Wrath"), aw, 0) / M.FIGHT end
        if R("Fire Blast") > 0 then
          local n_fb = min(cyc / fb_cd, max(0.0, rest) / (1.5 / haste))
          if n_fb > 0 then
            local fb_k = fire_hit(453 * R("Fire Blast"), 0.428, fire_c + 0.02 * T("Incineration", 0), nil, sp_f + 0.12 * k * s.intellect)
            local n_am2 = iff(K("Arcane Missiles"), max(0, rest - n_fb * 1.5 / haste) / (5 / haste), 0.0)
            local d2 = ab_k + n_aw * aw + n_fast * am + n_am2 * am + n_fb * fb_k
            local nm2 = "Arcane Blast cycle (" .. k .. " stack" .. iff(k > 1, "s", "") .. ", Fire Blast)"
            Py.set(comps, nm2, { d2, { { "Arcane Blast", ab_k }, { "Arcane Wrath", n_aw * aw }, { "Arcane Missiles (Missile Barrage)", n_fast * am },
              { "Arcane Missiles", n_am2 * am }, { "Fire Blast", n_fb * fb_k } } })
            local e2 = mk(nm2, "fill", d2 * b2n(R("Arcane Blast") > 0), cyc, { fixed_ct = true,
              cost_lv = M.COST["Arcane Blast"] * M.lin() * k * (k + 1) / 2 + lv_cost({ { "Arcane Wrath", 395, n_aw }, { "Arcane Missiles", 655, n_am2 }, { "Fire Blast", 340, n_fb } }) })
            e2.grp = { ["Fire Blast"] = n_fb }
            ent[#ent + 1] = e2
          end
        end
      end
      local plain_am = (1065 * R("Arcane Missiles") + 1.0 * sp_a) * gen * (M.spell_mult(t, hit, ac, cm_a))
      local m_fb = M.spell_mult(t, hit, c0, ice_cm)
      local frostbolt = (488 * R("Frostbolt") + 0.814 * sp_fr) * gen * m_fb
      local fb_dr = { "mage", "Frostbolt", 488, 0.814 * sp_fr, gen * m_fb, M.LV }
      local fb_ct = 3.0 - 0.1 * T("Improved Frostbolt", 0)
      local fb_cost = M.COST["Frostbolt"] * M.cost_r("Frostbolt") * (1 - 0.05 * T("Frost Channeling", 0))
      local blast = fire_hit(453 * R("Fire Blast"), 0.428, fire_c + 0.02 * T("Incineration", 0)) * b2n(R("Fire Blast") > 0)
      ent = Py.concat(ent, { mk("Arcane Missiles", "fill", plain_am, 5.0), mk("Frostbolt", "fill", frostbolt, fb_ct, { dr = fb_dr, cost_lv = fb_cost }),
        mk("Fire Blast", "cd", blast, 1.5, { cd = fb_cd, grp = { ["Fire Blast"] = 1.0 }, grp_cap = { ["Fire Blast"] = 1 / fb_cd } }) })
      ent = Py.concat(ent, nova_shatter(max(plain_am / 5.0, frostbolt / fb_ct), fb_ct, false))
      local v, share = M.rot_mana(key, s, ent, haste, M.cost_mult(key, T))
      for nm, comp in Py.items(comps) do
        local d, parts = comp[1], comp[2]
        if truthy(share[nm]) and d > 0 then
          local k_ = Py.pop(share, nm) / d
          for _, p in ipairs(parts) do
            if p[2] > 0 then Py.set(share, p[1], Py.get(share, p[1], 0) + k_ * p[2]) end
          end
        end
      end
      if truthy(pom) then Py.set(share, "Arcane Wrath (Presence of Mind)", pom) end
      return v + pom, share
    end
    local ae = (248.5 * R("Arcane Explosion") * 4 + 0.143 * 4 * sp_a) * gen * (M.spell_mult(t, hit, ac, cm_a))
    ent = { mk("Arcane Explosion", "fill", ae, 1.5) }
    if truthy(R("Flamestrike", "avail")) then
      ent[#ent + 1] = mk("Flamestrike", "dot", fire_hit(426 * R("Flamestrike") * 4, 0.176 * 4, fire_c, nil, nil, gen)
        + fire_hit(332 * R("Flamestrike") * 4, 0.11 * 4, fire_c, nil, nil, gen), 3.0, { dur = 8 })
    end
  end
  return M.rot_mana(key, s, ent, haste, M.cost_mult(key, T, fire_c))
end

M.mage = M.with_fight(mage)
M.FN.Mage = M.mage
M.STATS.Mage = mage_stats
