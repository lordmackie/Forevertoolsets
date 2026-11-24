-- Forever Toolset: panel beside the character sheet - each equipped item and its Gear Finder rank
local _, ns = ...
local P = {}
ns.Panel = P

local BACKDROP = {
  bgFile = "Interface\\Tooltips\\UI-Tooltip-Background", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
  tile = true, tileSize = 16, edgeSize = 16, insets = { left = 4, right = 4, top = 4, bottom = 4 },
}
local ROW_H, WIDTH = 16, 330
local frame, header, rows

-- hover a slot: the Gear Finder's top 3 for that row, with where to get them
local function showTop(row)
  local st, d = ns.state, row.data
  if not (st and d and d.list) then return end
  GameTooltip:SetOwner(row, "ANCHOR_RIGHT")
  GameTooltip:AddLine(d.rowName .. " - Gear Finder top picks")
  for i = 1, math.min(3, #d.list) do
    local it = ns.Ranking.Item(d.list[i])
    GameTooltip:AddLine(string.format("#%d %s", i, ns.Ranking.ItemName(d.list[i])))
    if it and it.src ~= "" then GameTooltip:AddLine("    " .. it.src, 0.7, 0.7, 0.7, true) end
  end
  if d.id then
    GameTooltip:AddLine(" ")
    GameTooltip:AddLine("Equipped: " .. ns.Ranking.ItemName(d.id) .. " - " .. d.rankText, 1, 1, 1, true)
  end
  GameTooltip:Show()
end

local function build()
  frame = CreateFrame("Frame", "ForeverToolsetPanel", CharacterFrame, "BackdropTemplate")
  frame:SetBackdrop(BACKDROP)
  frame:SetBackdropColor(0, 0, 0, 0.85)
  frame:SetSize(WIDTH, 40 + #ns.Character.SLOTS * ROW_H)
  frame:SetPoint("TOPLEFT", CharacterFrame, "TOPRIGHT", 54, 0)   -- clear of the side tabs that stick out of the character frame
  frame:SetFrameStrata("HIGH")
  header = frame:CreateFontString(nil, "OVERLAY", "GameFontNormal")
  header:SetPoint("TOPLEFT", 10, -10)
  header:SetPoint("TOPRIGHT", -10, -10)
  header:SetJustifyH("LEFT")
  rows = {}
  for i, s in ipairs(ns.Character.SLOTS) do
    local row = CreateFrame("Frame", nil, frame)
    row:SetSize(WIDTH - 20, ROW_H)
    row:SetPoint("TOPLEFT", 10, -28 - (i - 1) * ROW_H)
    row:EnableMouse(true)
    row:SetScript("OnEnter", showTop)
    row:SetScript("OnLeave", function() GameTooltip:Hide() end)
    row.slot = row:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    row.slot:SetPoint("LEFT")
    row.slot:SetWidth(62)
    row.slot:SetJustifyH("LEFT")
    row.slot:SetText(s[2])
    row.rank = row:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    row.rank:SetPoint("RIGHT")
    row.rank:SetWidth(92)
    row.rank:SetJustifyH("RIGHT")
    row.item = row:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    row.item:SetPoint("LEFT", row.slot, "RIGHT", 4, 0)
    row.item:SetPoint("RIGHT", row.rank, "LEFT", -4, 0)
    row.item:SetJustifyH("LEFT")
    row.item:SetWordWrap(false)
    rows[i] = row
  end
end

function P.Update(st)
  if not frame then return end
  st = st or ns.state
  if not st then return end
  local spec = ns.Specs[st.spec]
  header:SetText(string.format("Gear Finder: %s %s, level %d%s", spec.spec, spec.cls, st.level, st.specChosen and "" or " (auto)"))
  local lists = ns.Ranking.Lists(st.spec, st.level, st.faction)
  for i, s in ipairs(st.gearBySlot) do
    local row = rows[i]
    local rowName = ns.Ranking.RowForSlot(s.slot, lists and lists.mode)
    local d = { id = s.id, rowName = rowName, list = lists and lists.rows[rowName] }
    if s.id then
      local res = ns.Ranking.Rank(s.id, st)
      d.rankText = ns.Ranking.Describe(res)
      row.item:SetText(ns.Ranking.ItemName(s.id))
      if res.pos then
        row.rank:SetText((res.pos <= 3 and "|cff40ff40" or "|cffffd100") .. "#" .. res.pos .. "|r")
      elseif res.pct then
        row.rank:SetText(string.format("|cffff8040%d%% of #1|r", math.floor(res.pct * 100 + 0.5)))
      else
        row.rank:SetText("|cff888888-|r")
      end
    else
      d.rankText = "empty"
      row.item:SetText("|cff888888empty|r")
      row.rank:SetText("")
    end
    if s.slot == "Off Hand" and lists and lists.mode == "twohand" and not s.id then row.rank:SetText("|cff888888two-hander|r") end
    row.data = d
  end
end

local function attach()
  if frame or not CharacterFrame then return end
  build()
  frame:SetShown(ns.char.panel and PaperDollFrame and PaperDollFrame:IsVisible())
  if PaperDollFrame then
    PaperDollFrame:HookScript("OnShow", function() if ns.char.panel then frame:Show() P.Update() end end)
    PaperDollFrame:HookScript("OnHide", function() frame:Hide() end)
  end
  P.Update()
end

ns.On("PLAYER_LOGIN", function() attach() end)
ns.OnRefresh(function(st) attach() P.Update(st) end)

ns.Command("panel", "show or hide the Gear Finder panel beside the character sheet", function()
  ns.char.panel = not ns.char.panel
  if frame then frame:SetShown(ns.char.panel and PaperDollFrame and PaperDollFrame:IsVisible()) end
  ns.Print("character panel " .. (ns.char.panel and "on" or "off"))
end)
