-- Forever Toolset model: Priest damage (port of priest() in site/calc/py/model.py)
local _, ns = ...
local M, Py = ns.Model, ns.Py
local truthy, b2n, iff = Py.truthy, Py.b, Py.iff
local R, mk = M.R, M.mk

-- The Priest's stats step (see M.stats): no self-buffs; Mental Strength; spell power and hit for Shadow and Holy spells
-- (Spiritual Guidance, Shadow Focus, Holy Precision; sp and hit: the spec's own school), spell crit
local function priest_stats(key, buffs)
  local s = M.char(key); local T = M.Tget(s.tal)
  if truthy(T("Mental Strength")) then s.intellect = s.intellect * (1 + 0.02 * T("Mental Strength")) end
  local sp_sh, sp_h = M.spell_power(s, "shadow"), M.spell_power(s, "holy")
  if truthy(T("Spiritual Guidance")) then
    sp_h = sp_h + 0.016 * T("Spiritual Guidance") * s.spirit; sp_sh = sp_sh + 0.016 * T("Spiritual Guidance") * s.spirit
  end
  local hit_sh = s.hit + T("Shadow Focus", 0)
  local hit_h = s.hit + 6 * T("Holy Precision", 0)
  local shadow = key == "shadow-priest"
  return s, { sp_sh = sp_sh, sp_h = sp_h, scrit = M.spell_crit(s), hit_sh = hit_sh, hit_h = hit_h, sp = iff(shadow, sp_sh, sp_h),
    hit = iff(shadow, hit_sh, hit_h), reads = M.CASTER_READS }
end

-- The damage spells Mental Agility makes cheaper (the talent's class mask in Forever's game files, wowsims/forever). Not Mind
-- Blast, Mind Flay or Penance, nor Shadow Word: Death: an instant, but the mask leaves it out.
local MENTAL_AGILITY_SPELLS = { ["Shadow Word: Pain"] = true, ["Shadow Word: Pain x4"] = true, ["Devouring Plague"] = true,
  ["Smite"] = true, ["Holy Fire"] = true, ["Holy Nova"] = true }

local function priest(key, tname)
  local t = M.TGT[tname]; local n = t.n
  local s, v = priest_stats(key); local tal = s.tal; local T = M.Tget(tal)
  local haste = 1 + s.haste / 100
  local sp_sh, sp_h = v.sp_sh, v.sp_h
  local c = v.scrit
  local shadow = key == "shadow-priest"
  local pi = iff(truthy(T("Power Infusion")), 0.20 * M.up(15, 180), 0)
  local hit_sh = v.hit_sh
  local hit_h = v.hit_h
  -- Shadow Weaving (Blizzard's notes, Dec 7: 3% a stack, was 2%; Forever: 3 ranks, 33/67/100% chance, 5 stacks): +15% at 5 stacks,
  -- averaged over the build-up (one Shadow spell landing about every 2 s, so 5 stacks after 5 / (chance x 0.5) seconds)
  local sw_ramp, sw = 0, 0
  if truthy(T("Shadow Weaving")) then
    sw_ramp = 5 / (T("Shadow Weaving") / 3 * 0.5)
    sw = 0.15 * (1 - sw_ramp / (2 * M.FIGHT))
  end
  -- Shadow Weaving is a debuff on each target: in an AoE pull the other elites take only their own Shadow Word: Pain, so at most
  -- one stack, applied by that cast with the talent's chance (its ticks then get the 3%)
  local sw_one = iff(truthy(T("Shadow Weaving")), 0.03 * (T("Shadow Weaving", 0) / 3), 0)
  local sh_mult = 1 + 0.02 * T("Darkness", 0) + iff(truthy(T("Shadowform")), 0.10, 0) + sw + pi
  local sh_cm = iff(truthy(T("Shadowform")), 2.0, 1.5)
  local twin = 0.01 * T("Twin Disciplines", 0)
  local h_mult = 1 + 0.025 * T("Searing Light", 0) + pi
  local h_c = c + 0.01 * T("Holy Specialization", 0)
  local swp_dur = 18 + 3 * T("Improved Shadow Word: Pain", 0)
  local sm_sh = M.spell_mult(t, hit_sh, c, sh_cm)
  local swp = (762 * R("Shadow Word: Pain") * swp_dur / 18 + 1.0 * swp_dur / 18 * sp_sh) * (sh_mult + twin) * sm_sh
  local swp_o = (762 * R("Shadow Word: Pain") * swp_dur / 18 + 1.0 * swp_dur / 18 * sp_sh) * (sh_mult - sw + sw_one + twin) * sm_sh   -- on another elite
  local mb_cd = 8 - 0.5 * T("Improved Mind Blast", 0)
  local mb = (498 * R("Mind Blast") + 0.428 * sp_sh) * sh_mult * sm_sh
  local swd = (460.5 * R("Shadow Word: Death") + 0.428 * sp_sh) * (sh_mult + twin) * sm_sh
  local dp = (848 * R("Devouring Plague") + 0.8 * sp_sh) * (sh_mult + twin) * sm_sh
  -- Improved Mind Flay (Blizzard's notes, Dec 7: 18/25% a subsequent tick, was 10/20%; Wowhead's spell tooltip still shows 20%): ticks compound
  local imf = iff(T("Improved Mind Flay") == 2, (1 + 1.25 + 1.25 ^ 2) / 3, iff(T("Improved Mind Flay") == 1, (1 + 1.18 + 1.18 ^ 2) / 3, 1))
  local mf = (390 * R("Mind Flay", nil, nil, true) + 0.45 * sp_sh) * imf
    * iff(truthy(T("Mind Flay")) or truthy(R("Mind Flay", "avail")), 1, 0) * sh_mult * sm_sh
  local df = 0.1 * T("Divine Fury", 0)
  local sm_h = M.spell_mult(t, hit_h, h_c)
  local smite = (176.5 * R("Smite") + 0.714 * sp_h) * h_mult * sm_h
  local smite_dr = { "priest", "Smite", 176.5, 0.714 * sp_h, h_mult * sm_h, M.LV }
  local hf = (220 * R("Holy Fire") + 0.857 * sp_h) * h_mult * sm_h + (75 * R("Holy Fire") + 0.165 * sp_h) * h_mult * sm_h
  local pen = 3 * (92 * R("Penance", nil, nil, true) + 0.19 * sp_h) * h_mult * sm_h     -- 0.19 a bolt: the game files (wowsims/forever)
  local nova = (194.5 * R("Holy Nova", nil, nil, true) + 0.107 * sp_h) * iff(truthy(T("Holy Nova")) or truthy(R("Holy Nova", "avail")), 1, 0)
    * (h_mult + twin) * sm_h
  local ent
  if shadow then
    if n == 1 then
      ent = { mk("Shadow Word: Pain", "dot", swp, 1.5, { dur = swp_dur }), mk("Devouring Plague", "cd", dp, 1.5, { cd = 24 }),
        mk("Mind Blast", "cd", mb, 1.5, { cd = mb_cd }), mk("Shadow Word: Death", "cd", swd, 1.5, { cd = 18 }), mk("Mind Flay", "fill", mf, 3.0) }
    else
      ent = { mk("Shadow Word: Pain x4", "dot", swp + 3 * swp_o, 6.0, { dur = swp_dur }), mk("Devouring Plague", "cd", dp, 1.5, { cd = 24 }),
        mk("Mind Blast", "cd", mb, 1.5, { cd = mb_cd }), mk("Shadow Word: Death", "cd", swd, 1.5, { cd = 18 }), mk("Mind Flay", "fill", mf, 3.0) }
    end
  else
    local mb_h = (498 * R("Mind Blast") + 0.428 * sp_sh) * (1 + pi) * (M.spell_mult(t, s.hit, c))
    local swp_h = (762 * R("Shadow Word: Pain") + 1.0 * sp_sh) * (1 + twin + pi) * (M.spell_mult(t, s.hit, c))
    if n == 1 then
      ent = { mk("Shadow Word: Pain", "dot", swp_h, 1.5, { dur = 18 }) }
      if truthy(T("Penance")) then ent[#ent + 1] = mk("Penance", "cd", pen, 2.0, { cd = 12 }) end
      ent[#ent + 1] = mk("Mind Blast", "cd", mb_h, 1.5, { cd = 8 })
      ent[#ent + 1] = mk("Holy Fire", "dot", hf, 3.5 - df, { dur = 10 })
      ent[#ent + 1] = mk("Smite", "fill", smite, 2.5 - df, { dr = smite_dr })
    else
      ent = { mk("Holy Nova", "fill", nova * 4, 1.5, { always = true }), mk("Smite", "fill", smite, 2.5 - df, { dr = smite_dr }) }
    end
  end
  -- Mental Agility: 3 / 7 / 10% off the spells it reaches (Forever tooltip). It multiplies with Shadowform's half cost (cost_mult).
  local ma = 1 - ({ 0, 0.03, 0.07, 0.10 })[T("Mental Agility", 0) + 1]
  for _, e in ipairs(ent) do
    if MENTAL_AGILITY_SPELLS[e.name] then e.cost = M.COST[e.name] * ma end
  end
  return M.rot_mana(key, s, ent, haste, M.cost_mult(key, T))
end

M.priest = M.with_fight(priest)
M.FN.Priest = M.priest
M.STATS.Priest = priest_stats
