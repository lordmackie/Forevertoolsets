# WoW Forever addon development: Lua APIs for character, gear, talents and tooltips

Research date: 2026-11-22. Primary evidence is Blizzard's own UI source as mirrored in Gethe/wow-ui-source. That repo has a dedicated `forever` branch, with head commit "1.60.1 (71037)" dated 2026-11-20. For comparison I used `classic_era` at "1.15.9 (70576)" (2026-10-26) and `classic` (Mists Classic) at "5.5.4 (71060)" (2026-11-19). I read these by cloning the branches locally. Most claims below cite a file in that repo. "Inferred" means I read it from code and did not test it in game.

Abbreviations: **FE** = WoW Forever (game type `camelot`, 1.60.x); **ERA** = Classic Era 1.15.9; **MoP-C** = Mists of Pandaria Classic 5.5.4.

---

## Which client does WoW Forever run on? (build, interface number, flavor detection)

### Takeaway
WoW Forever is **not** a 1.15.x Classic Era client. It is its own game type, `camelot`, built on the **Mainline (retail/Midnight) UI engine**. The client is version 1.60.1 and the TOC Interface number is **16001**. It loads Mainline-family UI code with Camelot-specific overrides, so it has to be treated as a "modern API" client, much closer to retail 12.x than to Classic Era.

### Cited Findings
- The wow-ui-source repo has a `forever` branch alongside `classic_era`, `classic`, `classic_anniversary`, `classic_titan`, `live` and others. Its head commit is titled "1.60.1 (71037)" (2026-11-20). — [Gethe/wow-ui-source branches](https://github.com/Gethe/wow-ui-source/branches); [forever branch](https://github.com/Gethe/wow-ui-source/tree/forever)
- The Warcraft Wiki TOC table lists Forever at Interface `16001`, with TOC suffixes `_Forever` and `_Camelot` and AllowLoadGameType values `forever` and `camelot`. The `_Mainline` family suffix covers `standard`, `forever`, `camelot`, `plunderstorm` and `wowhack`. `_Classic` covers `vanilla`, `tbc`, `wrath`, `cata` and `mists`. The same table lists Classic Era at `11509`, Mists Classic at `50504` and Midnight at `120105`. The wiki notes that `camelot` may later be renamed `forever`. — [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- Blizzard's own TOCs in the forever branch gate files with `[AllowLoadGameType camelot]` and `[ExcludeLoadGameType camelot]`. Example: `Blizzard_PlayerSpells.toc` loads `[Game]/ClassTalents/Blizzard_ClassTalentsFrame.lua [AllowLoadGameType camelot]`. — [Blizzard_PlayerSpells.toc (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/Blizzard_PlayerSpells.toc)
- The FE GameTooltip comes from `Blizzard_GameTooltip/Mainline/GameTooltip.xml`. ERA and MoP-C use `Blizzard_GameTooltip/Classic/GameTooltip.xml`. — [forever GameTooltip.xml](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_GameTooltip/Mainline/GameTooltip.xml); [classic_era GameTooltip.xml](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_GameTooltip/Classic/GameTooltip.xml)
- A secondary guide site gives these details: build 1.60.1.69913 in beta and 70338 later; "the vast majority of APIs available in 12.1.5"; a developer quote, "we did opt for the modern API approach"; `WOW_PROJECT_ID = 18` (`WOW_PROJECT_CAMELOT`) on build 70338, but `1` (same as `WOW_PROJECT_MAINLINE`) on 69913; and "secret values" restrictions are active. — [wowforeverguides.com API cheat sheet](https://wowforeverguides.com/addons/api-cheatsheet) (secondary source; the author says it was not tested in game)
- FE's API docs include `C_GameRules.GetForeverExperiencePreset()`, which returns `preset` (a nilable `ForeverExperiencePreset`). — [GameRulesDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/GameRulesDocumentation.lua)
- FE unit APIs carry Midnight-era secret-value annotations. `UnitClass` and `UnitRace` are marked `SecretWhenUnitIdentityRestricted = true`. — [UnitDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/UnitDocumentation.lua)

### Inferences
- Ship a separate `MyAddon_Forever.toc` (or `_Camelot.toc`) with `## Interface: 16001`. Add `_Vanilla.toc` (11509) and `_Mists.toc` (50504) if you also target Classic. One addon folder can hold several TOCs.
- Don't detect Forever with `WOW_PROJECT_ID == WOW_PROJECT_CLASSIC`. Detect features instead, for example `C_Traits and C_ClassTalents and not GetTalentTabInfo`, or `C_GameRules and C_GameRules.GetForeverExperiencePreset`. `WOW_PROJECT_ID` changed between FE builds, according to the secondary source.
- Check the live number in game with `/dump select(4, GetBuildInfo())`.

### Gaps
- I found no first-party Blizzard addon-developer notice for Forever. The 16001 figure comes from Warcraft Wiki and guide sites, and is consistent with the 1.60.1 source build.
- I could not confirm the value of `WOW_PROJECT_CAMELOT` (18) in the source. The constant isn't referenced in the forever branch Lua I checked.

---

## Character: class, level, race, faction

### Takeaway
The classic unit functions exist on all three clients with the familiar return values: `UnitClass`, `UnitLevel`, `UnitRace` and `UnitFactionGroup`. On FE they are documented in the generated API docs with secret-value annotations. For your own `"player"` unit out of combat this should not matter.

### Cited Findings
- `className, classFilename, classID = UnitClass(unit)`. `className` is localized and marked `ConditionalSecret`. `classFilename` is the English token, e.g. "MAGE". `classID` is a number. — [UnitDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/UnitDocumentation.lua)
- `localizedRaceName, englishRaceName, raceID = UnitRace(unit)`. — same source
- `factionGroupTag, localized = UnitFactionGroup(unitName [, checkDisplayRace=false])`. `factionGroupTag` is "Alliance", "Horde" or "Neutral". — same source
- `result = UnitLevel(unit)`. — same source
- The FE talent UI lists class IDs 1, 2, 3, 4, 5, 7, 8, 9 and 11: Warrior, Paladin, Hunter, Rogue, Priest, Shaman, Mage, Warlock, Druid. That is the vanilla class set, with no DK, Monk, DH or Evoker. — [Camelot Blizzard_ClassTalentUtil.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/Camelot/ClassTalents/Blizzard_ClassTalentUtil.lua)

```lua
local className, classFile, classID = UnitClass("player")
local level = UnitLevel("player")
local raceName, raceFile, raceID = UnitRace("player")
local faction, factionLocalized = UnitFactionGroup("player")
-- Level-up: register PLAYER_LEVEL_UP (arg1 = new level). UnitLevel may lag by a frame inside the handler.
```

### Inferences
- These values are reliable from `PLAYER_LOGIN` onwards. Before that, inside `ADDON_LOADED` on the very first load, some unit data can be incomplete. That is long-standing behaviour and I did not re-verify it for FE.
- The secret-value flags apply when unit identity is restricted (Midnight-style combat or instance restrictions). For `"player"` they should not trigger. Still, a gear or talent addon shouldn't compare or concatenate `className` during combat on FE without an `issecretvalue()` guard.

### Gaps
- I didn't find exactly when "UnitIdentityRestricted" applies on FE.

---

## Gear: equipped item IDs, links, slots and stats

### Takeaway
`GetInventoryItemLink("player", slot)` and `GetInventoryItemID("player", slot)` work on all clients, using slots `INVSLOT_*` 0–19. FE keeps the **ammo slot (0)** and a ranged slot. Item info and stats live in `C_Item` on FE. The plain global `GetItemInfo` appears to be **absent on FE**, because no deprecation shim is loaded for the camelot game type. On ERA, `GetItemStats` is still a global. Write small shims and use `Item:CreateFromItemID(...):ContinueOnItemLoad()` for asynchronous loading.

### Cited Findings
- The slot constants are the same in FE `Blizzard_FrameXMLBase/Constants.lua`:
  - `INVSLOT_AMMO = 0`, `INVSLOT_HEAD = 1` (= `INVSLOT_FIRST_EQUIPPED`), `NECK 2`, `SHOULDER 3`, `BODY 4` (shirt), `CHEST 5`, `WAIST 6`, `LEGS 7`, `FEET 8`, `WRIST 9`, `HAND 10`
  - `FINGER1 11`, `FINGER2 12`, `TRINKET1 13`, `TRINKET2 14`, `BACK 15`, `MAINHAND 16`, `OFFHAND 17`, `RANGED 18`, `TABARD 19`

  — [Constants.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_FrameXMLBase/Constants.lua)
- The FE Camelot paper doll defines slot buttons named `CharacterHeadSlot`, `CharacterNeckSlot`, `CharacterShoulderSlot`, `CharacterBackSlot`, `CharacterChestSlot`, `CharacterShirtSlot`, `CharacterTabardSlot`, `CharacterWristSlot`, `CharacterHandsSlot`, `CharacterWaistSlot`, `CharacterLegsSlot`, `CharacterFeetSlot`, `CharacterFinger0Slot`, `CharacterFinger1Slot`, `CharacterTrinket0Slot`, `CharacterTrinket1Slot`, `CharacterMainHandSlot`, `CharacterSecondaryHandSlot`, `CharacterRangedSlot` and **`CharacterAmmoSlot`**. — [Camelot PaperDollFrame.xml](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_UIPanels_Game/Camelot/PaperDollFrame.xml)
- FE Blizzard code calls `GetInventoryItemID("player", button:GetID())` and `C_PaperDollInfo.GetInventorySlotInfo(slotName)`, which returns `invSlot, slotTexture, checkRelic`. `C_PaperDollInfo.GetInventorySlotInfoForInvSlot` also exists. — [Camelot PaperDollFrame.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_UIPanels_Game/Camelot/PaperDollFrame.lua); [PaperDollInfoDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/PaperDollInfoDocumentation.lua)
- The ERA generated docs have **no** `C_PaperDollInfo.GetInventorySlotInfo`, so ERA uses the global `GetInventorySlotInfo(slotName)`. — [PaperDollInfoDocumentation.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_APIDocumentationGenerated/PaperDollInfoDocumentation.lua)
- `C_Item` on FE includes `GetItemInfo`, `GetItemInfoInstant`, `GetItemStats`, `GetItemStatDelta`, `GetDetailedItemLevelInfo`, `GetCurrentItemLevel`, `GetItemLinkByGUID`, `GetItemNameByID`, `GetItemQualityByID`, `GetItemIconByID`, `IsItemDataCachedByID`, `RequestLoadItemData` and `RequestLoadItemDataByID`. — [ItemDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/ItemDocumentation.lua)
- `C_Item.GetItemInfo(itemInfo)` returns these 18 values in order:
  1. `itemName`, `itemLink`, `itemQuality`, `itemLevel`, `itemMinLevel`, `itemType`
  2. `itemSubType`, `itemStackCount`, `itemEquipLoc`, `itemTexture`, `sellPrice`, `classID`
  3. `subclassID`, `bindType`, `expansionID`, `setID` (nilable), `isCraftingReagent`, `itemDescription`

  The doc marks it `MayReturnNothing`, meaning nil until the item is cached. — same source
- `C_Item.GetItemStats(itemLink)` returns `statTable`, a table keyed by `ITEM_MOD_*` global-string keys. It takes a link, not an ID. — same source
- ERA's `C_Item` docs include `GetItemInfo`, `GetItemInfoInstant` and `RequestLoadItemDataByID`, but **not** `GetItemStats`. ERA still ships `Blizzard_DeprecatedItemScript`, which sets `GetItemInfo = C_Item.GetItemInfo`. — [ItemDocumentation.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_APIDocumentationGenerated/ItemDocumentation.lua); [Deprecated_ItemScript.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_DeprecatedItemScript/Deprecated_ItemScript.lua)
- The FE branch has no `Blizzard_DeprecatedItemScript`. `Blizzard_Deprecated.toc` only loads `Classic/*` for `classic` and `Mainline/*` for `mainline`. — [Blizzard_Deprecated.toc (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_Deprecated/Blizzard_Deprecated.toc)
- A secondary source agrees: "`GetItemInfo` is missing on 69913. Use `C_Item.GetItemInfo`." It also says to listen for `ITEM_DATA_LOAD_RESULT`. — [wowforeverguides.com API cheat sheet](https://wowforeverguides.com/addons/api-cheatsheet)
- Events on FE: `PLAYER_EQUIPMENT_CHANGED`, `UNIT_INVENTORY_CHANGED`, `GET_ITEM_INFO_RECEIVED` and `ITEM_DATA_LOAD_RESULT` all exist in the FE generated docs. — [Blizzard_APIDocumentationGenerated (forever)](https://github.com/Gethe/wow-ui-source/tree/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated)
- The Item object API is available on both clients: FE `Blizzard_ObjectAPI/Mainline/Item.lua` and ERA `Blizzard_ObjectAPI/Classic/Item.lua`, plus `ContinuableContainer.lua`. — [forever ObjectAPI](https://github.com/Gethe/wow-ui-source/tree/forever/Interface/AddOns/Blizzard_ObjectAPI/Mainline); [classic_era ObjectAPI](https://github.com/Gethe/wow-ui-source/tree/classic_era/Interface/AddOns/Blizzard_ObjectAPI/Classic)

```lua
-- Cross-client shims (put at the top of your addon)
local GetItemInfo  = (C_Item and C_Item.GetItemInfo)  or GetItemInfo
local GetItemStats = (C_Item and C_Item.GetItemStats) or GetItemStats
local GetSlotInfo  = (C_PaperDollInfo and C_PaperDollInfo.GetInventorySlotInfo) or GetInventorySlotInfo

local SLOTS = { "HeadSlot","NeckSlot","ShoulderSlot","ShirtSlot","ChestSlot","WaistSlot","LegsSlot",
  "FeetSlot","WristSlot","HandsSlot","Finger0Slot","Finger1Slot","Trinket0Slot","Trinket1Slot",
  "BackSlot","MainHandSlot","SecondaryHandSlot","RangedSlot","TabardSlot","AmmoSlot" }

local function ScanGear(callback)
  local gear = {}
  local container = ContinuableContainer:Create()
  for _, slotName in ipairs(SLOTS) do
    local slotID = GetSlotInfo(slotName)
    local itemID = GetInventoryItemID("player", slotID)
    if itemID then
      gear[slotID] = { itemID = itemID }
      container:AddContinuable(Item:CreateFromEquipmentSlot(slotID))
    end
  end
  container:ContinueOnLoad(function()
    for slotID, entry in pairs(gear) do
      entry.link  = GetInventoryItemLink("player", slotID)   -- carries enchant/suffix IDs
      entry.stats = entry.link and GetItemStats(entry.link) or {}
      entry.name, _, entry.quality, entry.ilvl = GetItemInfo(entry.link)
    end
    callback(gear)
  end)
end

local f = CreateFrame("Frame")
f:RegisterEvent("PLAYER_EQUIPMENT_CHANGED")        -- args: equipmentSlot, hasCurrent
f:SetScript("OnEvent", function(_, _, slot) ScanGear(function(g) --[[ refresh UI ]] end) end)
```

### Inferences
- Use `GetInventoryItemLink` rather than an ID when computing stats. The link carries random-suffix and enchant data ("of the Eagle" style items), and `GetItemStats` needs a link anyway.
- `PLAYER_EQUIPMENT_CHANGED` fires once per slot change. A full-set swap can fire it many times, so debounce it with `C_Timer.After(0.1, ...)`. `UNIT_INVENTORY_CHANGED` (arg: unit) fires more broadly, including bag changes on some clients. Prefer the former for gear.
- `GetItemStats` returns only base and template stats. It doesn't reliably include enchant stats or set bonuses. For exact numbers you would parse tooltip lines (`C_TooltipInfo.GetInventoryItem("player", slot)` on FE).
- On ERA, `Item:CreateFromEquipmentSlot` exists in the Classic ObjectAPI as well. If it doesn't, fall back to `Item:CreateFromItemID(itemID)`.

### Gaps
- I didn't confirm whether the global `GetInventorySlotInfo` and `GetItemStats` still exist on FE. Blizzard's FE UI code doesn't call them. Use the shims above.
- I didn't verify whether item stat values are "secret" on FE in any context.

---

## Talents: tree, ranks spent, specs and events

### Takeaway
This is the biggest difference between clients:
- **On FE, talents run on the trait system** (`C_Traits` / `C_ClassTalents` / `C_SpecializationInfo`), not the old `GetTalentInfo` tabs. The vanilla three-tree layout is drawn as **trait groups** inside one per-class trait tree. There is **one specialization ID per class**, and dual spec is a second **spec group** with its own combat config.
- **On ERA 1.15.9 (and MoP-C)**, the legacy `GetTalentInfo(tab, index)` is now only a Lua deprecation shim over a new `C_SpecializationInfo.GetTalentInfo(query)` table API. That shim loads only when the `loadDeprecationFallbacks` CVar is on.

### Cited Findings: Forever (trait system)
- FE ships `ClassTalentsDocumentation`, `SharedTraitsDocumentation`, `TraitConfigDocumentation` and `SpecializationInfoDocumentation`. Its talent UI is `Blizzard_PlayerSpells/Camelot/ClassTalents/*`, built on the Mainline ClassTalents frame. — [forever Blizzard_PlayerSpells](https://github.com/Gethe/wow-ui-source/tree/forever/Interface/AddOns/Blizzard_PlayerSpells)
- The Camelot talent frame does the following. — [Camelot Blizzard_ClassTalentsFrame.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/Camelot/ClassTalents/Blizzard_ClassTalentsFrame.lua)
  - It builds the per-tree headers (e.g. Arcane/Fire/Frost) from `C_Traits.GetGroupDisplayInfoByTreeID(treeID)`.
  - It reads points per tree from `C_Traits.GetGroupCurrencyInfo(configID, groupIDs)`.
  - It shows two tabs, `DUAL_SPEC_PRIMARY` and `DUAL_SPEC_SECONDARY`, chosen by `C_SpecializationInfo.GetActiveSpecGroup()`. The secondary tab is enabled when `GetNumSpecGroups() > 1`.
  - It loads each tab's talents with `C_SpecializationInfo.GetCombatConfigIDForSpecGroup(tabID)`.
- FE spec IDs, one per class: Mage 1482, Druid 1484, Hunter 1485, Paladin 1486, Priest 1487, Rogue 1488, Shaman 1489, Warlock 1490, Warrior 1491. — [Camelot Blizzard_ClassTalentUtil.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/Camelot/ClassTalents/Blizzard_ClassTalentUtil.lua)
- Signatures from FE docs. — [SharedTraitsDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/SharedTraitsDocumentation.lua); [ClassTalentsDocumentation.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/ClassTalentsDocumentation.lua); [SpecializationInfoDocumentation.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/SpecializationInfoDocumentation.lua)
  - Configs and trees:
    - `activeConfigID = C_ClassTalents.GetActiveConfigID()` (nilable)
    - `treeID = C_ClassTalents.GetTraitTreeForSpec(specID)`
    - `configInfo = C_Traits.GetConfigInfo(configID)`, a `TraitConfigInfo` with fields `ID, type, name, treeIDs[], usesSharedActionBars`
    - `nodeIDs = C_Traits.GetTreeNodes(treeID)`. The doc says: "Returns a list of nodeIDs, sorted ascending, for a given treeID. Contains nodes for all class specializations."
  - Nodes, entries and definitions:
    - `nodeInfo = C_Traits.GetNodeInfo(configID, nodeID)`. `TraitNodeInfo` fields: `ID, posX, posY, flags, entryIDs[], entryIDsWithCommittedRanks[], canPurchaseRank, canRefundRank, isAvailable, isVisible, isDisplayError, ranksPurchased, ranksIncreased, activeRank, currentRank, activeEntry{entryID,rank}?, nextEntry?, maxRanks, totalMaxRanks, type, visibleEdges[], meetsEdgeRequirements, groupIDs[], conditionIDs[], subTreeID?, subTreeActive?`
    - `entryInfo = C_Traits.GetEntryInfo(configID, entryID)`, a `TraitEntryInfo` with fields `definitionID?, subTreeID?, type, maxRanks, isAvailable, isDisplayError, conditionIDs[]`
    - `definitionInfo = C_Traits.GetDefinitionInfo(definitionID)`, a `TraitDefinitionInfo` with fields `spellID?, overrideName?, overrideSubtext?, overrideDescription?, overrideIcon?, overriddenSpellID?, subType?`
  - Groups and currency:
    - `displayInfos = C_Traits.GetGroupDisplayInfoByTreeID(treeID)`, a list of `TraitGroupDisplayInfo` with fields `groupID, treeID, skillLineID, orderIndex, displayName, icon`
    - `groupCurrencyInfos = C_Traits.GetGroupCurrencyInfo(configID, groupIDs)`, a list of `{traitNodeGroupID, currencyInfos = TreeCurrencyInfo[]}`
    - `treeCurrencyInfo = C_Traits.GetTreeCurrencyInfo(configID, treeID, excludeStagedChanges)`, a list of `TreeCurrencyInfo` with fields `traitCurrencyID, quantity` (unspent), `maxQuantity?, spent, spentInTree?`
  - Specs and spec groups:
    - `groupIndex = C_SpecializationInfo.GetActiveSpecGroup([isInspect, isPet])`
    - `configID = C_SpecializationInfo.GetCombatConfigIDForSpecGroup(groupIndex)`
    - `C_SpecializationInfo.GetSpecialization(...)`
    - `C_SpecializationInfo.GetSpecializationInfo(specializationIndex, isInspect, isPet, inspectTarget, sex, groupIndex)` returns `specId, name, description, icon, role, primaryStat, pointsSpent, background, previewPointsSpent, isUnlocked`
- Blizzard's own loadout exporter makes these points. — [Blizzard_ClassTalentImportExport.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/ClassTalents/Blizzard_ClassTalentImportExport.lua)
  - It iterates `C_Traits.GetTreeNodes(treeID)` and then `C_Traits.GetNodeInfo(configID, nodeID)`.
  - It treats `ranksPurchased` as the spent ranks, and `activeRank - ranksPurchased > 0` as "granted".
  - Node order is "ascending order by the nodeID", not tree position.
- Trait and talent events in FE docs:
  - Trait system: `TRAIT_CONFIG_UPDATED`, `TRAIT_NODE_CHANGED`, `TRAIT_TREE_CHANGED`, `TRAIT_TREE_CURRENCY_INFO_UPDATED`, `TRAIT_CONFIG_LIST_UPDATED`, `CONFIG_COMMIT_FAILED`
  - Talents and specs: `PLAYER_TALENT_UPDATE`, `ACTIVE_TALENT_GROUP_CHANGED`, `ACTIVE_COMBAT_CONFIG_CHANGED`, `SELECTED_LOADOUT_CHANGED`, `TALENTS_INVOLUNTARILY_RESET`
  - Legacy: `CHARACTER_POINTS_CHANGED` still exists in the FE docs.

  — [SharedTraitsDocumentation.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/SharedTraitsDocumentation.lua); [TalentConstants / SpecializationInfo docs (forever)](https://github.com/Gethe/wow-ui-source/tree/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated)
- Constants: `Constants.TraitConsts.INSPECT_TRAIT_CONFIG_ID = -1`, `STARTER_BUILD_TRAIT_CONFIG_ID = -2`, and `VIEW_TRAIT_CONFIG_ID`. — [TraitConstantsDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/TraitConstantsDocumentation.lua)
- The legacy global shims (`GetActiveTalentGroup`, `GetTalentTabInfo`, `GetTalentInfo` and so on) live in `Blizzard_DeprecatedSpecialization`, whose TOC says `## AllowLoadGameType: classic, standard`. That excludes camelot. In the forever branch, no Blizzard Lua calls a global `GetTalentInfo`, `GetNumTalentTabs`, `GetTalentTabInfo` or `GetUnspentTalentPoints`. — [Blizzard_DeprecatedSpecialization.toc (forever)](https://github.com/Gethe/wow-ui-source/tree/forever/Interface/AddOns/Blizzard_DeprecatedSpecialization)
- The secondary source says: "`GetTalentInfo` and `GetNumTalentTabs` are gone. Use `C_Traits`, since 'talents run on the trait system.'" — [wowforeverguides.com API cheat sheet](https://wowforeverguides.com/addons/api-cheatsheet)
- Warcraft Wiki's (retail) GetTalentInfo page shows the version icons for "Midnight and Forever" only on `GetTalentInfoByID` and `GetTalentInfoBySpecialization`. — [Warcraft Wiki: API GetTalentInfo](https://warcraft.wiki.gg/wiki/API_GetTalentInfo)

```lua
-- Forever: read the talent build (ranks per talent, points per tree)
local function ReadForeverTalents()
  local configID = C_ClassTalents.GetActiveConfigID()
  if not configID then return end                       -- nil very early in login; retry on TRAIT_CONFIG_UPDATED
  local configInfo = C_Traits.GetConfigInfo(configID)
  local treeID = configInfo and configInfo.treeIDs[1]
  if not treeID then return end

  -- tree tabs (Arcane/Fire/Frost...) = trait groups
  local trees, groupIDs = {}, {}
  for _, d in ipairs(C_Traits.GetGroupDisplayInfoByTreeID(treeID)) do
    trees[d.groupID] = { name = d.displayName, icon = d.icon, order = d.orderIndex, spent = 0, talents = {} }
    table.insert(groupIDs, d.groupID)
  end
  for _, g in ipairs(C_Traits.GetGroupCurrencyInfo(configID, groupIDs)) do
    local c = g.currencyInfos and g.currencyInfos[1]
    if c and trees[g.traitNodeGroupID] then trees[g.traitNodeGroupID].spent = c.spent end
  end

  for _, nodeID in ipairs(C_Traits.GetTreeNodes(treeID)) do
    local node = C_Traits.GetNodeInfo(configID, nodeID)
    if node and node.isVisible then
      local entryID = (node.activeEntry and node.activeEntry.entryID) or node.entryIDs[1]
      local entry = entryID and C_Traits.GetEntryInfo(configID, entryID)
      local def = entry and entry.definitionID and C_Traits.GetDefinitionInfo(entry.definitionID)
      local spellID = def and def.spellID
      local rec = {
        nodeID = nodeID, spellID = spellID,
        name = spellID and C_Spell.GetSpellName(spellID),
        rank = node.ranksPurchased, maxRank = node.maxRanks,
        x = node.posX, y = node.posY,                  -- pixel coords, NOT tier/column
      }
      local gid = node.groupIDs[1]
      if gid and trees[gid] then table.insert(trees[gid].talents, rec) end
    end
  end
  -- unspent points
  local cur = C_Traits.GetTreeCurrencyInfo(configID, treeID, false)
  local unspent = cur[1] and cur[1].quantity or 0
  return trees, unspent
end
```

### Cited Findings: Classic Era 1.15.9 and Mists Classic
- The ERA talent frame (`Blizzard_FrameXML/Vanilla/TalentFrameBase.lua`) does the following. — [Vanilla TalentFrameBase.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_FrameXML/Vanilla/TalentFrameBase.lua)
  - It calls `GetNumTalents(selectedTab, inspect, pet)` and `GetTalentPrereqs(...)`.
  - It calls `GetUnspentTalentPoints(inspect, pet, talentGroup)`.
  - It calls **`C_SpecializationInfo.GetTalentInfo(query)`** with `query = {specializationIndex = tab, talentIndex = i, isInspect, isPet, groupIndex}`.
  - It positions each button with `talentInfo.tier` and `talentInfo.column`.
- ERA `TalentInfoQuery` fields: `groupIndex?, isInspect=false, tier?, column?, target? (UnitToken), specializationIndex?, talentIndex?, isPet=false`. — [SpecializationInfoDocumentation.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_APIDocumentationGenerated/SpecializationInfoDocumentation.lua)
- ERA `TalentInfoResult` fields: `talentID, name, icon, tier, column, selected, available, spellID, isPVPTalentUnlocked, known, grantedByAura, rank, maxRank, meetsPrereq, previewRank, meetsPreviewPrereq, isExceptional, hasGoldBorder`. — same source
- ERA deprecation shim (only `if GetCVarBool("loadDeprecationFallbacks")`). — [Deprecated_Specialization_Vanilla.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_DeprecatedSpecialization/Deprecated_Specialization_Vanilla.lua)
  - `GetTalentInfo(tabIndex, talentIndex, isInspect, isPet, groupIndex)` returns `name, icon, tier, column, rank, maxRank, meetsPrereq, previewRank, meetsPreviewPrereq, isExceptional, hasGoldBorder, talentID`.
  - `GetTalentTabInfo(...)` now returns **`specId, name, description, icon, pointsSpent, background, previewPointsSpent, isUnlocked`**. The first value is a spec ID, not the old `name`.
  - `GetActiveTalentGroup = C_SpecializationInfo.GetActiveSpecGroup`.
- MoP-C (`Deprecated_Specialization_Mists.lua`) and the Cata shim have the same `GetTalentInfo` shim over `C_SpecializationInfo.GetTalentInfo`. — [classic_era branch Deprecated_Specialization_*.lua](https://github.com/Gethe/wow-ui-source/tree/classic_era/Interface/AddOns/Blizzard_DeprecatedSpecialization)
- The older Classic wiki signature, `name, iconTexture, tier, column, rank, maxRank, isExceptional, available = GetTalentInfo(tabIndex, talentIndex [, isInspect])`, carries a warning: the talent index "should not be expected to map to the placement of a talent within its tree", so use tier/column. The page is in the "Removed API/functions" category. — [Warcraft Wiki: API GetTalentInfo/Classic](https://warcraft.wiki.gg/wiki/API_GetTalentInfo/Classic)

```lua
-- Classic Era / Mists Classic: version-robust talent read
local function ReadClassicTalents()
  local out = {}
  for tab = 1, GetNumTalentTabs() do
    out[tab] = {}
    for i = 1, GetNumTalents(tab) do
      local t
      if C_SpecializationInfo and C_SpecializationInfo.GetTalentInfo then
        t = C_SpecializationInfo.GetTalentInfo({ specializationIndex = tab, talentIndex = i })
      else -- older builds: legacy positional API
        local name, icon, tier, column, rank, maxRank = GetTalentInfo(tab, i)
        t = name and { name = name, icon = icon, tier = tier, column = column, rank = rank, maxRank = maxRank }
      end
      if t then table.insert(out[tab], t) end
    end
    -- sort by position, never trust index order
    table.sort(out[tab], function(a, b) return a.tier == b.tier and a.column < b.column or a.tier < b.tier end)
  end
  return out, GetUnspentTalentPoints and GetUnspentTalentPoints() or UnitCharacterPoints("player")
end
```

### Inferences
- **Spec concept on FE:** there is effectively one "spec" per class, used only to look up the trait tree. The user-facing "spec" is the dual-spec group, primary or secondary. "Which tree is my main" has to come from comparing per-group `spent` values.
- **Talent identity on FE:** a stable key is the `nodeID`, or the `definitionID`/`spellID` of the node's entry. `GetTreeNodes` returns every node in the class tree. Filter with `isVisible`. You may also need to filter to nodes whose `groupIDs` match one of the display groups.
- **Rank fields:** `ranksPurchased` is the points spent. `activeRank` includes ranks granted by other sources. `currentRank` includes staged, uncommitted changes in the UI.
- **Events to rescan on FE:** `TRAIT_CONFIG_UPDATED` (arg: configID), `PLAYER_TALENT_UPDATE`, `ACTIVE_TALENT_GROUP_CHANGED` and `ACTIVE_COMBAT_CONFIG_CHANGED`. On ERA use `CHARACTER_POINTS_CHANGED` and `PLAYER_TALENT_UPDATE`.
- **Talent tooltips on FE** can be identified by `Enum.TooltipDataType.Traits` / spell tooltips. Not verified.

### Gaps
- I didn't verify in game whether `C_ClassTalents.GetActiveConfigID()` on FE returns the same config as `C_SpecializationInfo.GetCombatConfigIDForSpecGroup(GetActiveSpecGroup())`. The Camelot UI uses the latter.
- I didn't confirm whether `GetNumTalentTabs` / `GetTalentInfo` exist as C functions on FE. They are absent from Blizzard's FE Lua and docs, and the shims don't load for camelot. Treat them as absent.
- I didn't determine whether `posX`/`posY` map cleanly to a vanilla 4-column by 7-tier grid on FE. If needed, derive tier and column by normalizing `posY`/`posX` within each group.
- I didn't find whether FE exposes a talent import/export string that is compatible with Wowhead's Forever talent calculator.

---

## Tooltips: adding lines to item tooltips

### Takeaway
- **FE uses the Mainline tooltip system.** Its GameTooltip XML has **no `OnTooltipSetItem` script**, so you must use `TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, fn)`.
- **ERA and MoP-C still fire `OnTooltipSetItem`** from their Classic GameTooltip XML. `TooltipDataProcessor` exists there too, but the Classic `GameTooltipTemplate` doesn't use `TooltipDataHandlerMixin`, so item post-calls likely won't fire for normal item tooltips.
- For both, use `TooltipDataProcessor` when `GameTooltip.ProcessInfo` exists, and fall back to `HookScript("OnTooltipSetItem")` otherwise.

### Cited Findings
- Patch 10.0.2 (retail) API changes: "The following GameTooltip script handlers have been removed", including OnTooltipSetItem, OnTooltipSetUnit and OnTooltipSetSpell. "Usages of these script handlers should be replaced by registering callbacks with the new `TooltipDataProcessor.AddTooltipPostCall` function." It adds "callbacks registered with this mechanism are global", and that `TooltipDataProcessor.AllTypes` can be used. — [Warcraft Wiki: Patch 10.0.2/API changes](https://warcraft.wiki.gg/wiki/Patch_10.0.2/API_changes)
- FE `GameTooltipTemplate` is `mixin="GameTooltipDataMixin" inherits="SharedTooltipTemplate"`, with zero `OnTooltipSetItem` references. `ShoppingTooltipTemplate` is `mixin="TooltipDataHandlerMixin"`. `ShoppingTooltip1` and `ShoppingTooltip2` inherit it. — [forever GameTooltip.xml](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_GameTooltip/Mainline/GameTooltip.xml)
- ERA `GameTooltip.xml` declares `<OnTooltipSetItem function="GameTooltip_OnTooltipSetItem" />` on GameTooltip and `GameTooltip_OnTooltipSetShoppingItem` on `ShoppingTooltip1` and `ShoppingTooltip2`. It has no tooltip-data mixin. — [classic_era GameTooltip.xml](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_GameTooltip/Classic/GameTooltip.xml)
- `Blizzard_SharedXMLGame/Tooltip/TooltipDataHandler.lua` is **byte-identical** between the ERA and FE branches. It defines `TooltipDataProcessor.AddTooltipPreCall`, `AddTooltipPostCall`, `AddLinePreCall` and `AddLinePostCall`, and `TooltipDataHandlerMixin:ProcessInfo`. It also defines accessors such as `SetBagItem → C_TooltipInfo.GetBagItem`, `SetInventoryItem → GetInventoryItem`, `SetItemByID`, `SetMerchantItem` and `SetLootItem`. — [TooltipDataHandler.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_SharedXMLGame/Tooltip/TooltipDataHandler.lua); [same file (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_SharedXMLGame/Tooltip/TooltipDataHandler.lua)
- On FE, `GameTooltipDataMixin:GetItem()` is a "Temp replacement for GetX API that's been removed" that returns `TooltipUtil.GetDisplayedItem(self)`. — [forever GameTooltip.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_GameTooltip/Mainline/GameTooltip.lua)
- `TooltipUtil.GetDisplayedItem(tooltip)` checks `tooltip:IsTooltipType(Enum.TooltipDataType.Item)`. It then reads `tooltip:GetPrimaryTooltipData()` and uses `C_Item.GetItemLinkByGUID(data.guid)` or `data.hyperlink`. It returns `name, hyperlink, data.id`. — [TooltipUtil.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_SharedXMLGame/Tooltip/TooltipUtil.lua)
- `Enum.TooltipDataType`: `Item = 0`, `Spell = 1`, `Unit = 2`. — [TooltipInfoSharedDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/TooltipInfoSharedDocumentation.lua)
- On FE, `ItemRefTooltip` (chat-link popup) `inherits="GameTooltipTemplate" mixin="ItemRefTooltipMixin"`. `ItemRefShoppingTooltip1` and `ItemRefShoppingTooltip2` inherit `ShoppingTooltipTemplate`. — [forever ItemRef.xml](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_UIPanels_Game/Mainline/ItemRef.xml)

```lua
-- Cross-client item tooltip hook (Forever + Classic Era + Mists Classic)
local function AddLines(tooltip, link, itemID)
  if not link and not itemID then return end
  tooltip:AddLine("|cff66ccffForever Toolset:|r score 123")   -- your lines
  -- NOTE: in the post-call path, the tooltip is shown after callbacks run; calling Show() is harmless
end

if TooltipDataProcessor and GameTooltip.ProcessInfo then
  -- Forever (Mainline engine): global callback for every item tooltip, incl. ItemRef/Shopping
  TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, function(tooltip, data)
    if tooltip:IsForbidden() then return end
    local link
    if data then
      link = (data.guid and C_Item.GetItemLinkByGUID(data.guid)) or data.hyperlink
    end
    AddLines(tooltip, link, data and data.id)
  end)
else
  -- Classic Era / Classic: legacy script handler, hook each tooltip you care about
  local function OnSetItem(tooltip)
    local _, link = tooltip:GetItem()
    if link then AddLines(tooltip, link, GetItemInfoInstant(link)) end
  end
  for _, tt in ipairs({ GameTooltip, ItemRefTooltip, ShoppingTooltip1, ShoppingTooltip2, ItemRefShoppingTooltip1, ItemRefShoppingTooltip2 }) do
    if tt and tt:HasScript("OnTooltipSetItem") then tt:HookScript("OnTooltipSetItem", OnSetItem) end
  end
end
```

### Inferences
- On FE, `ShoppingTooltip1` and `ShoppingTooltip2` use `TooltipDataHandlerMixin`, not `GameTooltipDataMixin`. So they probably **lack `:GetItem()`**. Inside a post-call, use `data.hyperlink`/`data.guid`/`data.id` or `TooltipUtil.GetDisplayedItem(tooltip)` rather than `tooltip:GetItem()`.
- `data.id` is the item ID. `data.hyperlink` carries the full link, with suffix and enchant. Prefer the link for stat-based lines.
- Post-call callbacks are global: they fire for every tooltip that processes item data, including embedded and comparison tooltips. Filter with `tooltip == GameTooltip` etc. if you need to.
- Guard with `tooltip:IsForbidden()`, because some FE tooltips may be forbidden or secure in Midnight-era builds.

### Gaps
- I didn't confirm in game whether `TooltipDataProcessor.AddTooltipPostCall(Item)` also fires for some ERA tooltips, for example those that call `ProcessInfo` directly. The source suggests the standard ERA GameTooltip does not.
- I didn't verify whether `HookScript("OnTooltipSetItem")` throws on FE. On retail since 10.0.2 it errors because the script type no longer exists, and FE uses the same template. That is why the snippet checks `HasScript` first.

---

## Addon scaffolding: TOC, saved variables, load events, slash commands, a panel beside the character sheet

### Takeaway
The scaffolding is standard and unchanged. A TOC with `## SavedVariables` / `## SavedVariablesPerCharacter`, an `ADDON_LOADED` handler for your own addon name, `PLAYER_LOGIN` for world data, and `SLASH_NAME1` + `SlashCmdList` all work. `BackdropTemplate` exists on FE. The FE CharacterFrame is a **Camelot-specific redesign** (left and right panes, expand and collapse, gamepad footer), so anchor to `CharacterFrame` or `PaperDollFrame` generically and hook `OnShow`/`OnHide` rather than relying on classic child-frame names.

### Cited Findings
- TOC fields `## SavedVariables: MyAddonDB` and `## SavedVariablesPerCharacter: MyAddonCharDB`. Load order: the client runs your files, loads saved variables, then fires `ADDON_LOADED` for your addon. `PLAYER_LOGIN` fires after all non-load-on-demand addons load. `PLAYER_LOGOUT` is the last event before the save. A Sept 21 report of SavedVariables not restoring on FE was said to be fixed in 1.60.1.70009 (unverified). — [wowforeverguides.com API cheat sheet](https://wowforeverguides.com/addons/api-cheatsheet) (secondary)
- The guide also says to prefer the `Settings` API over `InterfaceOptions_AddCategory` for options panels. — same source
- `BackdropTemplate` is defined in FE `Blizzard_SharedXML/Backdrop.xml` as `<Frame name="BackdropTemplate" mixin="BackdropTemplateMixin" virtual="true">`. — [Backdrop.xml (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_SharedXML/Backdrop.xml)
- The FE Camelot `PaperDollFrame` is `<Frame name="PaperDollFrame" mixin="PaperDollFrameMixin" setAllPoints="true" ... parent="CharacterFrame">`, with a `PaperDollItemsFrame` child. `CharacterFrameMixin` has `Expand()`, `Collapse()`, `OnShow()` and `ShowSubFrame(frameName)`. The global `ToggleCharacter(tab, onlyShow)` still exists. Slot buttons anchor to `CharacterFrame.LeftPaneHost`. — [Camelot PaperDollFrame.xml](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_UIPanels_Game/Camelot/PaperDollFrame.xml); [Camelot CharacterFrame.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_UIPanels_Game/Camelot/CharacterFrame.lua); [Camelot PaperDollFrame.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_UIPanels_Game/Camelot/PaperDollFrame.lua)

```text
## MyToolset_Forever.toc
## Interface: 16001
## Title: Forever Toolset
## SavedVariables: ForeverToolsetDB
## SavedVariablesPerCharacter: ForeverToolsetCharDB
Core.lua
```

```lua
local ADDON = ...
local ev = CreateFrame("Frame")
ev:RegisterEvent("ADDON_LOADED")
ev:RegisterEvent("PLAYER_LOGIN")
ev:SetScript("OnEvent", function(self, event, arg1)
  if event == "ADDON_LOADED" and arg1 == ADDON then
    ForeverToolsetDB = ForeverToolsetDB or {}           -- SVs are available now
    ForeverToolsetCharDB = ForeverToolsetCharDB or {}
    self:UnregisterEvent("ADDON_LOADED")
  elseif event == "PLAYER_LOGIN" then
    -- safe to query unit/gear/talents; register change events here
  end
end)

SLASH_FOREVERTOOLSET1, SLASH_FOREVERTOOLSET2 = "/ftool", "/forevertoolset"
SlashCmdList.FOREVERTOOLSET = function(msg) Panel:SetShown(not Panel:IsShown()) end

-- Panel docked to the right of the character sheet
Panel = CreateFrame("Frame", "ForeverToolsetPanel", CharacterFrame, "BackdropTemplate")
Panel:SetSize(260, 420)
Panel:SetPoint("TOPLEFT", CharacterFrame, "TOPRIGHT", 4, 0)
Panel:SetBackdrop({ bgFile = "Interface\\Tooltips\\UI-Tooltip-Background",
  edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", edgeSize = 16,
  insets = { left = 4, right = 4, top = 4, bottom = 4 } })
Panel:SetBackdropColor(0, 0, 0, 0.85)
Panel.text = Panel:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
Panel.text:SetPoint("TOPLEFT", 10, -10); Panel.text:SetJustifyH("LEFT")
-- Only show on the paper-doll tab (CharacterFrame also hosts reputation/currency tabs)
PaperDollFrame:HookScript("OnShow", function() Panel:Show() end)
PaperDollFrame:HookScript("OnHide", function() Panel:Hide() end)
```

### Inferences
- Parenting to `CharacterFrame` makes the panel hide and show with the sheet automatically. Hooking `PaperDollFrame` limits it to the equipment tab. Because the FE CharacterFrame can `Expand()`/`Collapse()` its right pane, its width changes. Anchoring to `TOPRIGHT` keeps the panel flush either way.
- Use `HookScript` and `hooksecurefunc` rather than replacing Blizzard handlers, to avoid taint. This matters even more on Midnight-engine FE.
- The secondary source lists two risks on FE: `loadstring_untainted` is nil and secure snippets fail, and `PlaySoundFile` on interface paths is blocked. Neither should affect a read-only gear or talent panel.

### Gaps
- I didn't verify the exact FE `CharacterFrame` dimensions, or whether any Camelot child (e.g. a stats pane) already occupies the right-hand edge.
- I didn't find first-party confirmation that the SavedVariables bug is fixed on the live FE build.

---

## Inspecting other players (brief)

### Takeaway
`CanInspect(unit)` → `NotifyInspect(unit)` → wait for `INSPECT_READY(guid)` works on FE. After that, gear comes from `GetInventoryItemLink(unit, slot)` and talents from the trait system using `Constants.TraitConsts.INSPECT_TRAIT_CONFIG_ID` (-1). ERA uses the same inspect flow, with `isInspect = true` in the talent query.

### Cited Findings
- FE docs list `NotifyInspect(targetGUID: UnitToken)` and `CanInspect` in `PlayerScriptDocumentation`. The `INSPECT_READY` event exists. — [PlayerScriptDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/PlayerScriptDocumentation.lua)
- The Camelot talent frame registers `INSPECT_READY`. It compares `UnitGUID(inspectUnit) == inspecteeGUID` before refreshing, "The inspect config is replaced when data arrives". When inspecting it sets `Constants.TraitConsts.INSPECT_TRAIT_CONFIG_ID`. — [Camelot Blizzard_ClassTalentsFrame.lua](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/Camelot/ClassTalents/Blizzard_ClassTalentsFrame.lua); [Blizzard_ClassTalentsFrame.lua (forever, shared)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_PlayerSpells/ClassTalents/Blizzard_ClassTalentsFrame.lua)
- `C_Traits.HasValidInspectData()` exists on FE. — [SharedTraitsDocumentation.lua (forever)](https://github.com/Gethe/wow-ui-source/blob/forever/Interface/AddOns/Blizzard_APIDocumentationGenerated/SharedTraitsDocumentation.lua)
- FE has a Camelot `InspectPaperDollFrame.xml` that reuses the Mainline `InspectPaperDollFrame.lua`, which uses `C_PaperDollInfo.GetInventorySlotInfo`. — [forever Blizzard_InspectUI](https://github.com/Gethe/wow-ui-source/tree/forever/Interface/AddOns/Blizzard_InspectUI)
- The ERA `TalentInfoQuery` supports `isInspect` and `target`. — [SpecializationInfoDocumentation.lua (classic_era)](https://github.com/Gethe/wow-ui-source/blob/classic_era/Interface/AddOns/Blizzard_APIDocumentationGenerated/SpecializationInfoDocumentation.lua)

```lua
local insp = CreateFrame("Frame")
insp:RegisterEvent("INSPECT_READY")
insp:SetScript("OnEvent", function(_, _, guid)
  if UnitGUID("target") ~= guid then return end
  for slot = INVSLOT_FIRST_EQUIPPED, INVSLOT_LAST_EQUIPPED do
    local link = GetInventoryItemLink("target", slot)     -- may be nil until item cached; retry
  end
  -- Forever talents: C_Traits.GetNodeInfo(Constants.TraitConsts.INSPECT_TRAIT_CONFIG_ID, nodeID)
  ClearInspectPlayer()
end)
if CanInspect("target") and CheckInteractDistance("target", 1) ~= false then NotifyInspect("target") end
```

### Inferences
- Inspect requests are throttled server-side. Queue them, waiting about 1.5–2s between requests, and don't call them in combat.
- Inspected item links are sometimes nil on the first `INSPECT_READY` while the items load. Re-read them after `GET_ITEM_INFO_RECEIVED` / `ITEM_DATA_LOAD_RESULT` or a short timer.

### Gaps
- I didn't verify whether Midnight-era secret-value restrictions limit inspect data on FE in instances or in combat.
- I didn't verify the inspect range rules on FE (`CheckInteractDistance` is protected in some contexts on modern clients).
