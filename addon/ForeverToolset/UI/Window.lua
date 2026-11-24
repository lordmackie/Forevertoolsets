-- Forever Toolset: /fts window - Gear Finder top 3 for every slot, and the Build Calculator code
local _, ns = ...
local W = {}
ns.Window = W

local WIDTH, HEIGHT, ROW_H = 760, 470, 24
local frame, views, gearRows, title, specBtn, info, codeBox, notes
local current = "gear"

local function makeButton(parent, text, w)
  local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  b:SetSize(w or 90, 22)
  b:SetText(text)
  return b
end

local function itemCell(parent)
  local c = CreateFrame("Frame", nil, parent)
  c:SetSize(200, ROW_H)
  c:EnableMouse(true)
  c.text = c:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  c.text:SetAllPoints()
  c.text:SetJustifyH("LEFT")
  c.text:SetWordWrap(false)
  c:SetScript("OnEnter", function(self)
    if not self.id then return end
    GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
    local ok = pcall(GameTooltip.SetItemByID, GameTooltip, self.id)
    if not ok then GameTooltip:AddLine(ns.Ranking.ItemName(self.id)) end
    local it = ns.Ranking.Item(self.id)
    if it and it.src ~= "" then GameTooltip:AddLine("Source: " .. it.src, 0.7, 0.7, 0.7, true) end
    GameTooltip:Show()
  end)
  c:SetScript("OnLeave", function() GameTooltip:Hide() end)
  return c
end

local function build()
  local ok
  ok, frame = pcall(CreateFrame, "Frame", "ForeverToolsetWindow", UIParent, "BasicFrameTemplateWithInset")
  if not ok then frame = CreateFrame("Frame", "ForeverToolsetWindow", UIParent, "BackdropTemplate") end
  frame:SetSize(WIDTH, HEIGHT)
  frame:SetPoint("CENTER")
  frame:SetFrameStrata("DIALOG")
  frame:SetMovable(true)
  frame:EnableMouse(true)
  frame:RegisterForDrag("LeftButton")
  frame:SetScript("OnDragStart", frame.StartMoving)
  frame:SetScript("OnDragStop", frame.StopMovingOrSizing)
  frame:Hide()
  table.insert(UISpecialFrames, "ForeverToolsetWindow")     -- Escape closes it

  title = frame:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  title:SetPoint("TOP", 0, -6)
  title:SetText("Forever Toolset")

  local tabs = { { "gear", "Gear Finder" }, { "dps", "DPS" }, { "export", "Build code" } }
  views = {}
  for i, t in ipairs(tabs) do
    local b = makeButton(frame, t[2], 110)
    b:SetPoint("TOPLEFT", 14 + (i - 1) * 116, -30)
    b:SetScript("OnClick", function() W.Show(t[1]) end)
    local v = CreateFrame("Frame", nil, frame)
    v:SetPoint("TOPLEFT", 14, -84)
    v:SetPoint("BOTTOMRIGHT", -14, 14)
    v:Hide()
    views[t[1]] = v
  end

  specBtn = makeButton(frame, "Spec", 200)
  specBtn:SetPoint("TOPRIGHT", -14, -30)
  specBtn:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  specBtn:SetScript("OnClick", function(_, button)
    local st = ns.state
    if not st then return end
    if button == "RightButton" then ns.char.spec = nil
    else
      local list = ns.Character.SpecsFor(st.className)
      local i = 0
      for k, key in ipairs(list) do if key == st.spec then i = k end end
      ns.char.spec = list[i % #list + 1]
    end
    ns.Refresh()
  end)
  specBtn:SetScript("OnEnter", function(self)
    GameTooltip:SetOwner(self, "ANCHOR_BOTTOM")
    GameTooltip:AddLine("Left-click: next spec")
    GameTooltip:AddLine("Right-click: guess from talents")
    GameTooltip:Show()
  end)
  specBtn:SetScript("OnLeave", function() GameTooltip:Hide() end)

  info = frame:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
  info:SetPoint("TOPLEFT", 16, -60)
  info:SetPoint("TOPRIGHT", -16, -60)
  info:SetJustifyH("LEFT")

  -- gear view: one line per Gear Finder row, #1 #2 #3
  local g = views.gear
  gearRows = {}
  for i, rowName in ipairs(ns.RankRows) do
    local r = CreateFrame("Frame", nil, g)
    r:SetSize(WIDTH - 28, ROW_H)
    r:SetPoint("TOPLEFT", 0, -(i - 1) * ROW_H)
    r.label = r:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
    r.label:SetPoint("LEFT")
    r.label:SetWidth(90)
    r.label:SetJustifyH("LEFT")
    r.label:SetText(rowName)
    r.cells = {}
    for k = 1, 3 do
      local c = itemCell(r)
      c:SetPoint("LEFT", 96 + (k - 1) * 212, 0)
      r.cells[k] = c
    end
    r.row = rowName
    gearRows[i] = r
  end
  local note = g:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  note:SetPoint("BOTTOMLEFT", 0, 0)
  note:SetPoint("BOTTOMRIGHT", 0, 0)
  note:SetJustifyH("LEFT")
  g.note = note

  -- DPS view: the Build Calculator's three results, with the rotation behind each
  local dv = views.dps
  -- row 1 = damage; row 2 (placed under the tallest damage column) = threat for tanks, healing for healers
  dv.cols, dv.cols2 = {}, {}
  for k = 1, 3 do
    for _, set in ipairs({ dv.cols, dv.cols2 }) do
      local col = dv:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      col:SetPoint("TOPLEFT", (k - 1) * 244, 0)
      col:SetWidth(236)
      col:SetJustifyH("LEFT")
      col:SetJustifyV("TOP")
      col:SetSpacing(3)
      set[k] = col
    end
  end
  dv.note = dv:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  dv.note:SetPoint("BOTTOMLEFT", 0, 0)
  dv.note:SetPoint("BOTTOMRIGHT", 0, 0)
  dv.note:SetJustifyH("LEFT")
  dv.note:SetSpacing(3)

  -- export view: the code in a selectable box (addons can't write to the clipboard)
  local e = views.export
  local help = e:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
  help:SetPoint("TOPLEFT")
  help:SetPoint("TOPRIGHT")
  help:SetJustifyH("LEFT")
  help:SetText("Press Ctrl+C to copy (Cmd+C on a Mac), then paste it into the Build Calculator's Build code panel on forevertoolsets.vercel.app.")
  codeBox = CreateFrame("EditBox", nil, e, "InputBoxTemplate")
  codeBox:SetPoint("TOPLEFT", 6, -40)
  codeBox:SetPoint("TOPRIGHT", -6, -40)
  codeBox:SetHeight(24)
  codeBox:SetAutoFocus(false)
  pcall(codeBox.SetMaxLetters, codeBox, 0)
  codeBox:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
  codeBox:SetScript("OnMouseUp", function(self) self:SetFocus() self:HighlightText() end)
  codeBox:SetScript("OnTextChanged", function(self, user) if user then self:SetText(self.code or "") self:HighlightText() end end)
  codeBox:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  notes = e:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  notes:SetPoint("TOPLEFT", 0, -80)
  notes:SetPoint("TOPRIGHT", 0, -80)
  notes:SetJustifyH("LEFT")
  notes:SetSpacing(4)
end

function W.Update(st)
  if not (frame and frame:IsShown()) then return end
  st = st or ns.state
  if not st then return end
  frame:SetHeight(HEIGHT)                                -- the DPS view grows it when it needs a second row
  local spec = ns.Specs[st.spec]
  specBtn:SetText(spec.spec .. " " .. spec.cls .. (st.specChosen and "" or " (auto)"))
  local tal = st.talents
  local trees = {}
  for _, tree in ipairs(ns.Talents[st.cls] or {}) do trees[#trees + 1] = tostring(tal and tal.trees[tree.name] or 0) end
  info:SetText(string.format("Level %d %s · talents %s%s · role for the calculator: %s · %s",
    st.level, st.className, table.concat(trees, "/"),
    tal and tal.unspent > 0 and (" (" .. tal.unspent .. " unspent)") or "", st.role, st.faction == 2 and "Horde" or "Alliance"))

  if current == "gear" then
    local lists = ns.Ranking.Lists(st.spec, st.level, st.faction)
    for _, r in ipairs(gearRows) do
      local list = lists and lists.rows[r.row] or {}
      local skip = r.row == "Off Hand" and lists and lists.mode ~= "normal"
      for k = 1, 3 do
        local c, id = r.cells[k], not skip and list[k] or nil
        c.id = id
        if skip and k == 1 then c.text:SetText(lists.mode == "dual" and "|cff888888not used: #1 and #2 weapons fill both hands|r"
          or "|cff888888not used: #1 weapon is two-handed|r")
        else c.text:SetText(id and (k .. ". " .. ns.Ranking.ItemName(id)) or (k == 1 and not skip and "|cff888888nothing usable|r" or "")) end
      end
    end
    views.gear.note:SetText(lists and table.concat(lists.notes, "  ") or "No rankings for this spec.")
  elseif current == "dps" then
    W.UpdateDps(st)
  else
    local code, warns = ns.Export.Code(st)
    codeBox.code = code
    codeBox:SetText(code)
    codeBox:SetCursorPosition(0)
    notes:SetText(#warns > 0 and ("|cffffd100Notes:|r\n- " .. table.concat(warns, "\n- ")) or "")
  end
end

-- one result column: big number, rotation, then the abilities by damage (like the site's rotation boxes)
local function column(title, value, rotation, detail, note, unit, extra)
  local lines = { "|cffffd100" .. title .. "|r", string.format("|cffffffff%.1f %s|r", value or 0, unit or "DPS") }
  if rotation then lines[#lines + 1] = "|cff66ccff" .. rotation .. "|r" end
  local rows = {}
  for k, v in pairs(detail or {}) do rows[#rows + 1] = { k, v } end
  table.sort(rows, function(a, b) if a[2] ~= b[2] then return a[2] > b[2] end return a[1] < b[1] end)
  local tot = 0
  for _, r in ipairs(rows) do tot = tot + r[2] end
  for i = 1, math.min(8, #rows) do
    local r = rows[i]
    local more = extra and extra[r[1]] and ("  " .. extra[r[1]]) or ""
    lines[#lines + 1] = string.format("%s  |cffaaaaaa%.1f (%d%%)%s|r", r[1], r[2], tot > 0 and math.floor(r[2] / tot * 100 + 0.5) or 0, more)
  end
  if note then lines[#lines + 1] = "|cff888888" .. note .. "|r" end
  return table.concat(lines, "\n")
end

-- plain text column (no number breakdown), e.g. the healer's mana
local function textColumn(title, value, lines_)
  local lines = { "|cffffd100" .. title .. "|r", "|cffffffff" .. value .. "|r" }
  for _, l in ipairs(lines_) do lines[#lines + 1] = l end
  return table.concat(lines, "\n")
end

local function tallest(cols)
  local h = 0
  for k = 1, 3 do
    if (cols[k]:GetText() or "") ~= "" then h = math.max(h, cols[k]:GetStringHeight() or 0) end
  end
  return h
end

function W.UpdateDps(st)
  local dv = views.dps
  local res, err = ns.Calc.Run(st)
  for k = 1, 3 do dv.cols[k]:SetText("") dv.cols2[k]:SetText("") end
  if not res then dv.note:SetText("|cffff8040The calculation failed: " .. tostring(err) .. "|r") return end
  if res.unported then
    local what = res.unported == "class" and (st.className .. " isn't") or ("the " .. res.unported .. " role isn't")
    dv.note:SetText("In-game numbers for " .. what .. " ported yet. Use the Build code tab and the website's Build Calculator for now.")
    if res.unported ~= "heal" then return end
  end
  local d = res.dps
  if not d then dv.note:SetText("No damage rotation for this build.") return end
  dv.cols[1]:SetText(column("Single target", d.st, d.rotation, d.st_detail))
  dv.cols[2]:SetText(column("Burst AoE (4 elites, 30 s)", d.aoe, d.rotation_aoe, d.aoe_detail, d.note_aoe))
  dv.cols[3]:SetText(column("Sustained AoE (pulls, no drinking)", d.aoe_sus, d.rotation_aoe_sus, d.aoe_sus_detail, d.note_aoe_sus))
  local notes = { string.format("Same model as the website's Build Calculator: one elite of level %d (the calculator's level is 9 + talent points: %d).",
    res.level, res.points) }
  if res.unported == "heal" then notes[#notes + 1] = "Healing (HPS) isn't ported yet; the DPS above is your damage rotation." end
  if d.note then notes[#notes + 1] = d.note end
  local row2 = false
  if res.tps then
    local t = res.tps
    dv.cols2[1]:SetText(column("Threat: single target", t.st, t.rotation, t.st_detail, t.note, "TPS"))
    dv.cols2[2]:SetText(column("Threat: AoE (4 elites)", t.aoe, t.rotation_aoe, t.aoe_detail, nil, "TPS"))
    row2 = true
  end
  if res.hps then
    local h = res.hps
    local per = {}
    for k, v in pairs(h.casts or {}) do per[k] = string.format("%s/min", v) end
    dv.cols2[1]:SetText(column("Healing: one target, non-stop", h.hps, nil, h.detail, nil, "HPS", per))
    dv.cols2[2]:SetText(textColumn("Mana",
      not h.oom_s and "Never out of mana within 30 min"
        or h.oom_s < 60 and string.format("Out of mana after %d s", math.floor(h.oom_s + 0.5))
        or string.format("Out of mana after %.1f min", h.oom_s / 60),
      { string.format("Mana pool  |cffaaaaaa%d|r", math.floor((h.mana or 0) + 0.5)),
        string.format("Mana spent per second  |cffaaaaaa%.1f|r", h.spend or 0) }))
    row2 = true
  end
  if res.level ~= st.level then notes[#notes + 1] = string.format("|cffffd100You are level %d, so the numbers are for level %d.|r", st.level, res.level) end
  dv.note:SetText(table.concat(notes, "\n"))
  -- place the second row under the tallest damage column and grow the window if it needs room
  local h1 = tallest(dv.cols)
  local need = h1
  if row2 then
    for k = 1, 3 do
      dv.cols2[k]:ClearAllPoints()
      dv.cols2[k]:SetPoint("TOPLEFT", (k - 1) * 244, -(h1 + 18))
    end
    need = h1 + 18 + tallest(dv.cols2)
  end
  need = need + 16 + (dv.note:GetStringHeight() or 0)
  frame:SetHeight(math.max(HEIGHT, math.ceil(need) + 84 + 14 + 6))
end

function W.Show(view)
  if not frame then build() end
  current = view or current
  for k, v in pairs(views) do v:SetShown(k == current) end
  frame:Show()
  W.Update()
  if current == "export" then codeBox:SetFocus() codeBox:HighlightText() end
end

function W.Toggle()
  if frame and frame:IsShown() then frame:Hide() else W.Show() end
end

ns.OnRefresh(function(st) W.Update(st) end)
