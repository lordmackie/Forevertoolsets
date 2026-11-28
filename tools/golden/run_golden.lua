-- Golden test of the Lua port of the Build Calculator model against the Python reference.
--   luajit tools/golden/run_golden.lua [class ...]        (run from the repo root; LuaJIT = Lua 5.1, like WoW)
-- Reads tools/golden/ref/{payloads,outputs}.jsonl (written by golden.py), runs addon/ForeverToolset/Model/*.lua on every
-- payload of a ported class, and compares: headline DPS and every candidate rotation's raw totals and breakdowns
-- (relative 1e-9), rotation names and sheet (exact), rounded details (within 0.1). The 'chart-row' cases (the published
-- DPS Charts) run E.evaluate with the same arguments and compare every result, breakdown and rotation raw.
local ROOT = arg[0]:match("^(.*)/tools/golden/") or "."
package.path = ROOT .. "/tools/golden/?.lua;" .. package.path
local J = require("json")
local ADDON = ROOT .. "/addon/ForeverToolset/"

-- The model's files in the addon's load order: the .toc's Data\ModelData.lua and Model\*.lua lines (the .toc is the one
-- hand-written list of the addon's files).
local ns, nload = {}, 0
for l in io.lines(ADDON .. "ForeverToolset.toc") do
  l = l:gsub("%s+$", "")
  if l == "Data\\ModelData.lua" or l:match("^Model\\[^\\]+%.lua$") then
    assert(loadfile(ADDON .. l:gsub("\\", "/")))("ForeverToolset", ns)
    nload = nload + 1
  end
end
assert(nload > 1, "no model files found in ForeverToolset.toc")
local M, E, Py = ns.Model, ns.Engine, ns.Py

local only = {}
for i = 1, #arg do only[arg[i]] = true end

local function lines(path)
  local out = {}
  for l in io.lines(path) do out[#out + 1] = l end
  return out
end
local P = lines(ROOT .. "/tools/golden/ref/payloads.jsonl")
local O = lines(ROOT .. "/tools/golden/ref/outputs.jsonl")

local TOL = 1e-9
local function close(a, b)
  if type(a) ~= "number" or type(b) ~= "number" then return false end
  return math.abs(a - b) <= TOL * math.max(1, math.abs(b))
end

local fails, checked, skipped, worst = {}, 0, 0, 0
local function fail(id, what) fails[#fails + 1] = id .. ": " .. what end

local function cmp_br(id, where, got, want)
  for k, v in pairs(want) do
    if not close(got[k], v) then fail(id, where .. "[" .. k .. "] " .. tostring(got[k]) .. " vs " .. tostring(v)) return end
    local d = math.abs(got[k] - v) / math.max(1, math.abs(v))
    if d > worst then worst = d end
  end
  for k in pairs(got) do if want[k] == nil then fail(id, where .. " extra key " .. k) return end end
end

local function denull(t)            -- JSON null -> nil (a gear profile's empty off hand, ranged, wand)
  if type(t) ~= "table" then return t end
  for k, v in pairs(t) do if v == J.null then t[k] = nil else denull(v) end end
  return t
end
local function lua_profile(g)       -- a chart gear profile as Lua sees it: null, and an empty {} (falsy in Python), are nil
  denull(g)
  for _, k in ipairs({ "mh", "oh", "ranged", "wand" }) do if type(g[k]) == "table" and next(g[k]) == nil then g[k] = nil end end
  return g
end
local function nums(t)              -- the numbers of a breakdown (an insertion-ordered Py.od or a plain table)
  local out = {}
  if t == nil or t == J.null then return out end
  if t.__k then for k, v in Py.items(t) do if type(v) == "number" then out[k] = v end end
  else for k, v in pairs(t) do if type(v) == "number" then out[k] = v end end end
  return out
end

-- the character sheet: rows {label, unbuffed, model}; a JSON null model cell (equal to Unbuffed) is false in Lua
local function cmp_sheet(id, got, want)
  if type(got) ~= "table" then fail(id, "sheet missing") return end
  if #got ~= #want then fail(id, "sheet rows " .. #got .. " vs " .. #want) end
  for k, row in ipairs(want) do
    local g = got[k]
    if not g or g[1] ~= row[1] then fail(id, "sheet row " .. k .. " " .. tostring(g and g[1]) .. " vs " .. tostring(row[1])) else
      for c = 2, 3 do
        local w, x = row[c], g[c]
        if w == J.null then w = false end
        if not (x == w or close(x, w)) then
          fail(id, "sheet " .. tostring(row[1]) .. "[" .. c .. "] " .. tostring(x) .. " vs " .. tostring(w))
        end
      end
    end
  end
end

-- the DPS Charts: one chart spec through E.evaluate, every result raw
local function chart_row(id, a, want)
  local ok, got = pcall(E.evaluate, a.cls, a.talents, lua_profile(a.gear_profile),
    { spec = a.spec, mode = a.mode, survival_ranged = a.survival_ranged })
  if not ok then fail(id, "error " .. tostring(got)) return end
  if got.level ~= want.level then fail(id, "level " .. tostring(got.level)) end
  for _, kind in ipairs({ "dps", "tps" }) do
    local w, g = want[kind], got[kind]
    if (w == nil) ~= (g == nil) then fail(id, kind .. " presence") elseif w then
      for r, wr in pairs(w) do
        local gr = g[r]
        if not gr then fail(id, kind .. "." .. r .. " missing") else
          if not close(gr.value, wr.value) then fail(id, kind .. "." .. r .. " " .. tostring(gr.value) .. " vs " .. tostring(wr.value)) end
          local d = math.abs(gr.value - wr.value) / math.max(1, math.abs(wr.value))
          if d > worst then worst = d end
          if gr.rotation ~= wr.rotation then fail(id, kind .. "." .. r .. " rotation " .. tostring(gr.rotation)) end
          cmp_br(id, kind .. "." .. r, nums(gr.breakdown), nums(wr.breakdown))
        end
      end
    end
  end
  local wh, gh = want.hps, got.hps
  if (wh == nil) ~= (gh == nil) then fail(id, "hps presence") elseif wh then
    if gh.rotation ~= wh.rotation then fail(id, "hps rotation") end
    for _, f in ipairs({ "value", "mps", "mana", "regen" }) do
      if not close(gh[f], wh[f]) then fail(id, "hps." .. f .. " " .. tostring(gh[f]) .. " vs " .. tostring(wh[f])) end
    end
    if (wh.oom_s == J.null) ~= (gh.oom_s == nil) or (gh.oom_s ~= nil and not close(gh.oom_s, wh.oom_s)) then fail(id, "hps.oom_s") end
    cmp_br(id, "hps.breakdown", nums(gh.breakdown), nums(wh.breakdown))
    cmp_br(id, "hps.casts", nums(gh.casts), nums(wh.casts))
  end
  cmp_sheet(id, got.sheet, want.sheet)
end

local t0 = os.clock()
for i = 1, #P do
  local p, o = J.decode(P[i]), J.decode(O[i])
  local cls = p.payload.cls
  if p.mode == "chart-row" then
    if next(only) == nil or only[cls] then
      checked = checked + 1
      chart_row(p.mode .. " " .. p.id, p.payload, J.decode(o.out))
    else skipped = skipped + 1 end
  elseif M.FN[cls] and (next(only) == nil or only[cls]) and (p.payload.role ~= "tank" or E.TANK_FN[cls]) then
    local id = p.mode .. " " .. p.id
    local ok, res = pcall(E.calculate, p.payload, p.mode)
    local want = J.decode(o.out)
    if not ok then fail(id, "error " .. tostring(res))
    else
      checked = checked + 1
      if res.errors then fail(id, "rotation errors: " .. table.concat(res.errors, "; ")) end
      -- debug runs: every candidate rotation, raw
      local wr, gr = want.debug.runs, res.debug.runs
      if #wr ~= #gr then fail(id, "runs " .. #gr .. " vs " .. #wr) else
        for k = 1, #wr do
          local a, b = gr[k], wr[k]
          if a.key ~= b.key then fail(id, "run key " .. a.key .. " vs " .. b.key) end
          for _, f in ipairs({ "st", "ae", "aes" }) do
            if not close(a[f], b[f]) then fail(id, b.key .. "." .. f .. " " .. tostring(a[f]) .. " vs " .. tostring(b[f])) end
            local d = math.abs(a[f] - b[f]) / math.max(1, math.abs(b[f]))
            if d > worst then worst = d end
          end
          for _, f in ipairs({ "b1", "b2", "b4" }) do cmp_br(id, b.key .. "." .. f, a[f], b[f]) end
        end
      end
      -- headline result
      local wd, gd = want.dps, res.dps
      if (wd == J.null) ~= (gd == nil) then fail(id, "dps presence") elseif gd then
        for _, f in ipairs({ "rotation", "rotation_aoe", "rotation_aoe_sus", "note_aoe", "note_aoe_sus" }) do
          if gd[f] ~= wd[f] then fail(id, f .. " '" .. tostring(gd[f]) .. "' vs '" .. tostring(wd[f]) .. "'") end
        end
        for _, f in ipairs({ "st_detail", "aoe_detail", "aoe_sus_detail" }) do
          for k, v in pairs(wd[f]) do
            if type(gd[f][k]) ~= "number" or math.abs(gd[f][k] - v) > 0.1001 then fail(id, f .. "[" .. k .. "]") end
          end
        end
      end
      -- tanks: threat and damage of every scenario, raw; headline threat
      local wt, gt = want.debug.tank, res.debug.tank
      if (wt == nil) ~= (gt == nil) then fail(id, "tank presence") elseif wt then
        for tn, w in pairs(wt) do
          local g = gt[tn]
          if not g then fail(id, "tank " .. tn .. " missing") else
            for _, f in ipairs({ "tps", "dps" }) do
              if not close(g[f], w[f]) then fail(id, "tank " .. tn .. "." .. f .. " " .. tostring(g[f]) .. " vs " .. tostring(w[f])) end
            end
            cmp_br(id, "tank " .. tn .. ".tps_br", g.tps_br, w.tps_br)
            cmp_br(id, "tank " .. tn .. ".dps_br", g.dps_br, w.dps_br)
          end
        end
        local wT, gT = want.tps, res.tps
        for _, f in ipairs({ "st", "aoe" }) do if not close(gT[f], wT[f]) then fail(id, "tps." .. f) end end
        for _, f in ipairs({ "rotation", "rotation_aoe", "note" }) do
          if gT[f] ~= wT[f] then fail(id, "tps." .. f .. " '" .. tostring(gT[f]) .. "' vs '" .. tostring(wT[f]) .. "'") end
        end
        for _, f in ipairs({ "st_detail", "aoe_detail" }) do
          for k, v in pairs(wT[f]) do
            if type(gT[f][k]) ~= "number" or math.abs(gT[f][k] - v) > 0.1001 then fail(id, "tps." .. f .. "[" .. k .. "]") end
          end
        end
        if wd ~= J.null and gd and gd.note ~= wd.note then fail(id, "dps note") end
      end
      -- healers: HPS, mana spend, casts (raw), time until out of mana
      if res.unported ~= "heal" then
        local wh, gh = want.debug.heal, res.debug.heal
        if (wh == nil) ~= (gh == nil) then fail(id, "heal presence") elseif wh then
          if gh.key ~= wh.key then fail(id, "heal key " .. tostring(gh.key) .. " vs " .. tostring(wh.key)) end
          for _, f in ipairs({ "hps", "mps" }) do
            if not close(gh[f], wh[f]) then fail(id, "heal." .. f .. " " .. tostring(gh[f]) .. " vs " .. tostring(wh[f])) end
          end
          cmp_br(id, "heal.br", gh.br, wh.br)
          cmp_br(id, "heal.casts", gh.casts, wh.casts)
          local wH, gH = want.hps, res.hps
          if (wH.oom_s == J.null) ~= (gH.oom_s == nil) or (gH.oom_s ~= nil and not close(gH.oom_s, wH.oom_s)) then
            fail(id, "hps.oom_s " .. tostring(gH.oom_s) .. " vs " .. tostring(wH.oom_s))
          end
          for _, f in ipairs({ "mana", "spend" }) do if not close(gH[f], wH[f]) then fail(id, "hps." .. f) end end
          if gH.rotation ~= wH.rotation then fail(id, "hps.rotation " .. tostring(gH.rotation) .. " vs " .. tostring(wH.rotation)) end
          for _, f in ipairs({ "detail", "casts" }) do
            for k, v in pairs(wH[f]) do
              if type(gH[f][k]) ~= "number" or math.abs(gH[f][k] - v) > 0.1001 then fail(id, "hps." .. f .. "[" .. k .. "]") end
            end
            for k in pairs(gH[f]) do if wH[f][k] == nil then fail(id, "hps." .. f .. " extra " .. k) end end
          end
        end
      end
      cmp_sheet(id, res.sheet, want.sheet)             -- character sheet
    end
  else
    skipped = skipped + 1
  end
end
print(string.format("%d checked, %d skipped (classes/roles not ported), %d failures, worst relative difference %.2e, %.1f s",
  checked, skipped, #fails, worst, os.clock() - t0))
for k = 1, math.min(25, #fails) do print("  " .. fails[k]) end
os.exit(#fails == 0 and 0 or 1)
