# WoW Forever client and addon APIs

Full sourced research: `reports/WoW Forever addon development.md` and `research_notes/WoW Forever addon development/*.md` in the repo.

## The client
- WoW Forever is its own Battle.net product (`wowf`, internal name "Camelot"), not Classic Era / SoD / Anniversary. Launched 2026-11-04. Version on the user's Mac: **1.60.1.71037**.
- It runs the **modern Midnight (12.x) engine with vanilla game data** ("includes all Modern changes up to 12.1.5"). So addons use the modern API, not the 1.15 Classic Era API.
- TOC: `## Interface: 16001`. Suffixes `_Forever.toc` / `_Camelot.toc` exist; a plain `ForeverToolset.toc` works. `_Mainline.toc` also loads on Forever (beware loading a retail build).
- Install folder (verified): `/Applications/World of Warcraft/_forever_/Interface/AddOns/`. SavedVariables: `_forever_/WTF/Account/<account>/SavedVariables/` (the account folder name contains `#`, quote paths).
- Midnight "addon disarmament" applies (secret values, `C_RestrictedActions`, no combat-computation addons). Reading your own gear/talents out of combat, tooltips, frames and slash commands all work. Wrap reads with `ns.Safe` (`issecretvalue`) anyway.
- Blizzard addon policy: free, readable code, no in-game ads/donation asks.

## Verified in game (probe on a level-32 Mage)
| Need | Works | Absent |
|---|---|---|
| Class/level/race/faction | `UnitClass` → `"Mage","MAGE",8`; `UnitLevel`; `UnitRace`; `UnitFactionGroup` | — |
| Build info | `GetBuildInfo()` → `"1.60.1","71037",...,16001` | — |
| Equipped items | `GetInventoryItemID("player", slot)`, `GetInventoryItemLink`; slot 18 = ranged/wand/relic (vanilla layout, ammo 0) | — |
| Item data | `C_Item.GetItemInfo`, `C_Item.GetItemStats`, `C_Item.GetItemInfoInstant` | globals `GetItemInfo`, `GetItemStats` |
| Talents | `C_ClassTalents.GetActiveConfigID` → `C_Traits.GetConfigInfo(id).treeIDs[1]` → `GetTreeNodes` → `GetNodeInfo` (`ranksPurchased`, `activeEntry`, `entryIDs`, `groupIDs`, `posX/posY`) → `GetEntryInfo` → `GetDefinitionInfo` → `C_Spell.GetSpellName(spellID)`; trees = `GetGroupDisplayInfoByTreeID` ("Arcane","Fire","Frost"); unspent = `GetTreeCurrencyInfo(cfg, tree, false)[1].quantity` | `GetTalentInfo`, `GetNumTalentTabs`, `GetTalentTabInfo`, `GetUnspentTalentPoints` |
| Tooltips | `TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item, fn(tooltip, data))`, item id = `data.id` | `OnTooltipSetItem` |
| Encoding | `C_EncodingUtil` exists (`SerializeJSON`, `EncodeBase64`, ...) — the addon still uses its own pure-Lua JSON/base64 so offline tests run | — |
| Frames | `CharacterFrame`, `PaperDollFrame` (hook OnShow/OnHide), `BasicFrameTemplateWithInset`, `UIPanelButtonTemplate`, `InputBoxTemplate`, `BackdropTemplate` | — |

The Mage tree had 53 nodes; spent ranks summed to 23 at level 32 (9 + points = level). Talent spell names matched `site/calc/talents.json` names exactly for Mage. Use names (English client) — `talents.json` has no spell IDs.

## Events used
`PLAYER_LOGIN`, `ADDON_LOADED`, `PLAYER_EQUIPMENT_CHANGED`, `PLAYER_LEVEL_UP`, `TRAIT_CONFIG_UPDATED`, `PLAYER_TALENT_UPDATE`, `ACTIVE_TALENT_GROUP_CHANGED`, `ACTIVE_COMBAT_CONFIG_CHANGED` → debounced `ns.Refresh()` (0.3 s `C_Timer.After`), which re-reads the character into `ns.state` and calls every `ns.OnRefresh` listener.

## Dev loop
1. `tools/deploy.sh` on Mac, `tools\deploy.ps1` on Windows (link; `--copy` if the client ever ignores symlinks — it hasn't).
2. Lua edits → `/reload`. New/renamed `.toc` (and to be safe, new files in the TOC) → restart the client.
3. To verify an API: add it to `Probe.lua` (`try(fn, ...)` records `{ok, r}` or `{ok=false, err}`; `plain()` strips secret values/functions), user runs `/fts probe` then `/reload`; read the file:
   ```lua
   dofile(arg[1]); local p = ForeverToolsetDB.probe  -- run as `lua script.lua "<path>"`
   ```
4. Errors in event handlers print as `Forever Toolset: error in EVENT: ...` in chat.

## Lua runtime notes
WoW runs Lua 5.1: no `&`/`//`, `bit.band` exists, `unpack` is global, integers print without `.0`. Test offline with **LuaJIT** (`brew install luajit`), not the installed Lua 5.5 (different number formatting/semantics). On Windows: Node from `choco install nodejs-lts` (`C:\Program Files\nodejs`; run the rankings test as `LUA="C:/Program Files (x86)/Lua/5.1/lua.exe" node tools/addon_test.mjs`), Lua 5.1 from `choco install lua` (`C:\Program Files (x86)\Lua\5.1\lua.exe`) and a Python 3.12+ (the site runs 3.12; 3.11's `sum()` differs). Microsoft's old C runtime (that Lua build, and WoW on Windows) misrounds `%.1f`: exact ties (2.25 as `2.3`, Python `2.2`) and some non-ties (1.4499… as `1.5`, Python `1.4`). So the sheet never uses printf for decimals: `Py.f1` and `Py.round1` decide the digit with exact arithmetic and match Python's `'%.1f'` / `round(x, 1)` for every double. The golden check has no expected failures on Windows. Per-function limits (200 locals, 60 upvalues, 2^18 constants) are far from reached. In-game `calculate()` costs ~1–5 ms — no frame splitting needed.
