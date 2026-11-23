-- Forever Toolset: read the logged-in character (class, level, faction, equipped items, talents, spec)
local _, ns = ...
local Safe = ns.Safe
local C = {}
ns.Character = C

-- inventory slot -> the Build Calculator's slot name (site/calc/index.html SLOTS)
C.SLOTS = {
  { 1, "Head" }, { 2, "Neck" }, { 3, "Shoulder" }, { 15, "Back" }, { 5, "Chest" }, { 9, "Wrist" }, { 10, "Hands" },
  { 6, "Waist" }, { 7, "Legs" }, { 8, "Feet" }, { 11, "Finger 1" }, { 12, "Finger 2" }, { 13, "Trinket 1" },
  { 14, "Trinket 2" }, { 16, "Main Hand" }, { 17, "Off Hand" }, { 18, "Ranged" },
}
-- Build Calculator roles per class (site/calc/index.html ROLES)
C.ROLES = {
  warrior = { "dps", "tank" }, paladin = { "dps", "tank", "heal" }, hunter = { "dps" }, rogue = { "dps" },
  priest = { "dps", "heal" }, shaman = { "dps", "tank", "heal" }, mage = { "dps" }, warlock = { "dps" },
  druid = { "dps", "tank", "heal" },
}
local ROLE_OF_SPEC = { tank = "tank", heal = "heal" }   -- Gear Finder role -> calculator role (everything else: dps)

local function capitalize(s) return s:sub(1, 1):upper() .. s:sub(2):lower() end

-- ---------- talents (Forever uses the trait system: one class tree, the three vanilla trees are groups) ----------
local function activeConfigID()
  local id = C_ClassTalents and C_ClassTalents.GetActiveConfigID and C_ClassTalents.GetActiveConfigID()
  if not id and C_SpecializationInfo and C_SpecializationInfo.GetActiveSpecGroup then
    local g = C_SpecializationInfo.GetActiveSpecGroup()
    id = g and C_SpecializationInfo.GetCombatConfigIDForSpecGroup(g)
  end
  return id
end

-- returns { ranks = {siteName = rank}, spent, unspent, trees = {siteTree = points}, unknown = {names} } or nil, reason
function C.ReadTalents(cls)
  if not (C_Traits and C_ClassTalents) then return nil, "this client has no trait talent API" end
  local configID = activeConfigID()
  if not configID then return nil, "talents are not loaded yet" end
  local info = C_Traits.GetConfigInfo(configID)
  local treeID = info and info.treeIDs and info.treeIDs[1]
  if not treeID then return nil, "no talent tree found" end

  -- site talent name -> site tree name, for this class
  local siteTree = {}
  for _, tree in ipairs(ns.Talents[cls] or {}) do
    for _, t in ipairs(tree.talents) do siteTree[t.n] = tree.name end
  end

  local out = { ranks = {}, spent = 0, trees = {}, unknown = {} }
  for _, nodeID in ipairs(C_Traits.GetTreeNodes(treeID) or {}) do
    local node = C_Traits.GetNodeInfo(configID, nodeID)
    local rank = node and Safe(node.ranksPurchased) or 0
    if node and rank > 0 then
      local entryID = (node.activeEntry and node.activeEntry.entryID) or (node.entryIDs and node.entryIDs[1])
      local entry = entryID and C_Traits.GetEntryInfo(configID, entryID)
      local def = entry and entry.definitionID and C_Traits.GetDefinitionInfo(entry.definitionID)
      local name = def and (def.overrideName ~= "" and def.overrideName or nil)
      if not name and def and def.spellID then name = C_Spell.GetSpellName(def.spellID) end
      if name then
        out.ranks[name] = (out.ranks[name] or 0) + rank
        out.spent = out.spent + rank
        local tree = siteTree[name]
        if tree then out.trees[tree] = (out.trees[tree] or 0) + rank
        else table.insert(out.unknown, name) end
      end
    end
  end
  local cur = C_Traits.GetTreeCurrencyInfo(configID, treeID, false)
  out.unspent = cur and cur[1] and Safe(cur[1].quantity) or 0
  table.sort(out.unknown)
  return out
end

-- ---------- spec: the tree with the most points, unless the player picked one ----------
function C.SpecsFor(className)
  local list = {}
  for key, s in pairs(ns.Specs) do if s.cls == className then list[#list + 1] = key end end
  table.sort(list)
  return list
end

function C.GuessSpec(className, trees)
  local best, bestPts = nil, -1
  for _, tree in ipairs(ns.Talents[className:lower()] or {}) do
    local pts = trees and trees[tree.name] or 0
    if pts > bestPts then best, bestPts = tree.name, pts end
  end
  if best == "Feral Combat" then return "feral-dps-druid" end
  for key, s in pairs(ns.Specs) do
    if s.cls == className and s.spec == best then return key end
  end
  return C.SpecsFor(className)[1]
end

-- ---------- everything at once: ns.state ----------
function C.Update()
  local _, classFile = UnitClass("player")
  classFile = Safe(classFile)
  if not classFile then return end
  local cls = classFile:lower()
  local st = {
    cls = cls, className = capitalize(cls),
    level = Safe(UnitLevel("player")) or 0,
    faction = ({ Alliance = 1, Horde = 2 })[Safe(UnitFactionGroup("player")) or ""] or 1,
    gear = {}, gearBySlot = {},
  }
  for _, s in ipairs(C.SLOTS) do
    local id = Safe(GetInventoryItemID("player", s[1]))
    if id then st.gear[s[2]] = id end
    st.gearBySlot[#st.gearBySlot + 1] = { slot = s[2], invSlot = s[1], id = id }
  end
  local tal, why = C.ReadTalents(cls)
  st.talents, st.talentError = tal, why
  st.autoSpec = C.GuessSpec(st.className, tal and tal.trees)
  local chosen = ns.char.spec
  if not (chosen and ns.Specs[chosen] and ns.Specs[chosen].cls == st.className) then chosen = nil end
  st.spec = chosen or st.autoSpec
  st.specChosen = chosen ~= nil
  local role = ROLE_OF_SPEC[ns.Specs[st.spec] and ns.Specs[st.spec].role] or "dps"
  if ns.char.role and tContains(C.ROLES[cls] or {}, ns.char.role) then role = ns.char.role end
  st.role = role
  ns.state = st
  return st
end

-- ---------- commands ----------
ns.Command("spec", "set the spec used for rankings (e.g. /fts spec fury-warrior); /fts spec auto to guess from talents", function(arg)
  local st = ns.state or C.Update()
  arg = (arg or ""):lower()
  if arg == "" or arg == "auto" then
    ns.char.spec = nil
  elseif ns.Specs[arg] and ns.Specs[arg].cls == st.className then
    ns.char.spec = arg
  else
    ns.Print("specs for " .. st.className .. ": " .. table.concat(C.SpecsFor(st.className), ", "))
    return
  end
  ns.Refresh()
  ns.Print("spec: " .. (ns.char.spec or "auto (from talents)"))
end)

ns.Command("role", "set the Build Calculator role for the export (dps, tank or heal); /fts role auto", function(arg)
  local st = ns.state or C.Update()
  arg = (arg or ""):lower()
  if arg == "" or arg == "auto" then ns.char.role = nil
  elseif tContains(C.ROLES[st.cls] or {}, arg) then ns.char.role = arg
  else ns.Print(st.className .. " roles: " .. table.concat(C.ROLES[st.cls] or {}, ", ")) return end
  ns.Refresh()
  ns.Print("role: " .. (ns.char.role or "auto (from spec)"))
end)
