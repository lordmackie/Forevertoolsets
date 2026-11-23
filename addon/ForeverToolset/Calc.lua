-- Forever Toolset: run the Build Calculator model (Model/*.lua, a port of site/calc/py) on the logged-in character.
-- The payload is built exactly like the site's calculate() in site/calc/index.html, so the numbers are the site's.
local _, ns = ...
local Calc = {}
ns.Calc = Calc

local ORDER = { "Head", "Neck", "Shoulder", "Back", "Chest", "Wrist", "Hands", "Waist", "Legs", "Feet",
  "Finger 1", "Finger 2", "Trinket 1", "Trinket 2", "Main Hand", "Off Hand", "Ranged" }

-- the talents the website knows (unknown names are left out, as in the export)
function Calc.SiteTalents(st)
  local known, out = {}, {}
  for _, tree in ipairs(ns.Talents[st.cls] or {}) do for _, x in ipairs(tree.talents) do known[x.n] = true end end
  for name, rank in pairs(st.talents and st.talents.ranks or {}) do if known[name] then out[name] = rank end end
  return out
end

function Calc.Payload(st)
  local gear = {}
  local mh = st.gear["Main Hand"] and ns.Ranking.Item(st.gear["Main Hand"])
  local twoHanded = mh and mh.slot == "Two-Hand"
  for _, sl in ipairs(ORDER) do
    local it = st.gear[sl] and ns.Ranking.Item(st.gear[sl])
    if it and not (sl == "Off Hand" and twoHanded) then
      gear[#gear + 1] = { slot = (sl:gsub(" %d$", "")), equip = it.slot, type = it.type, stats = it.stats, speed = it.speed }
    end
  end
  return { cls = st.className, role = st.role, talents = Calc.SiteTalents(st), gear = gear }
end

local cache = {}
function Calc.Run(st)
  if not ns.Engine then return nil, "the calculator model is not loaded" end
  local key = ns.Export.JSON(Calc.Payload(st))
  if cache.key == key then return cache.res end
  ns.Model.MODE = "elite"
  local ok, res = pcall(ns.Engine.calculate, Calc.Payload(st))
  if not ok then return nil, tostring(res) end
  cache.key, cache.res = key, res
  return res
end

ns.Command("dps", "show the Build Calculator's DPS for your character", function()
  if ns.Window then ns.Window.Show("dps") end
end)
