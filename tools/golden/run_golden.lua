-- Golden test of the Lua port of the Build Calculator model against the Python reference.
--   luajit tools/golden/run_golden.lua [class ...]        (run from the repo root; LuaJIT = Lua 5.1, like WoW)
-- Reads tools/golden/ref/{payloads,outputs}.jsonl (written by golden.py), runs addon/ForeverToolset/Model/*.lua on every
-- payload of a ported class, and compares: headline DPS and every candidate rotation's raw totals and breakdowns
-- (relative 1e-9), rotation names and sheet (exact), rounded details (within 0.1).
local ROOT = arg[0]:match("^(.*)/tools/golden/") or "."
package.path = ROOT .. "/tools/golden/?.lua;" .. package.path
local J = require("json")
local ADDON = ROOT .. "/addon/ForeverToolset/"

local ns = {}
for _, f in ipairs({ "Data/ModelData.lua", "Model/Py.lua", "Model/Lp.lua", "Model/Core.lua", "Model/Priest.lua", "Model/Mage.lua",
  "Model/Ret60.lua", "Model/Tank60.lua", "Model/Paladin.lua", "Model/Heal.lua", "Model/Druid.lua", "Model/Shaman.lua", "Model/Warrior.lua", "Model/Hunter.lua", "Model/Rogue.lua", "Model/Warlock.lua",
  "Model/Engine.lua" }) do
  assert(loadfile(ADDON .. f))("ForeverToolset", ns)
end
local M, E = ns.Model, ns.Engine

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

local t0 = os.clock()
for i = 1, #P do
  local p, o = J.decode(P[i]), J.decode(O[i])
  local cls = p.payload.cls
  if M.FN[cls] and (next(only) == nil or only[cls]) and (p.payload.role ~= "tank" or E.TANK_FN[cls]) then
    local id = p.mode .. " " .. p.id
    M.MODE = p.mode
    local ok, res = pcall(E.calculate, p.payload)
    M.MODE = "elite"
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
          for _, f in ipairs({ "detail", "casts" }) do
            for k, v in pairs(wH[f]) do
              if type(gH[f][k]) ~= "number" or math.abs(gH[f][k] - v) > 0.1001 then fail(id, "hps." .. f .. "[" .. k .. "]") end
            end
            for k in pairs(gH[f]) do if wH[f][k] == nil then fail(id, "hps." .. f .. " extra " .. k) end end
          end
        end
      end
      -- character sheet
      for k, row in ipairs(want.sheet) do
        local g = res.sheet[k]
        if not g or g[1] ~= row[1] or not (g[2] == row[2] or close(g[2], row[2])) then
          fail(id, "sheet " .. tostring(row[1]) .. " " .. tostring(g and g[2]) .. " vs " .. tostring(row[2]))
        end
      end
    end
  else
    skipped = skipped + 1
  end
end
print(string.format("%d checked, %d skipped (classes/roles not ported), %d failures, worst relative difference %.2e, %.1f s",
  checked, skipped, #fails, worst, os.clock() - t0))
for k = 1, math.min(25, #fails) do print("  " .. fails[k]) end
os.exit(#fails == 0 and 0 or 1)
