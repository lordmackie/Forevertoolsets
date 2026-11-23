# WoW Forever addon: embedding static data, packaging and distribution

Research date: 2026-11-22. Scope: how a "where does my equipped gear rank" addon for WoW Forever should ship the Gear Finder dataset (28 class/spec combos x levels 10-60 x top-3 per slot, from about 15,000 items) as static Lua data, and how to package and distribute it.

**The client is not a Classic-branch client.** The brief assumed a modern Classic build. Warcraft Wiki's Patch 1.60.1 notes say Forever "shares Mainline WoW's UI architecture, including the vast majority of APIs available in 12.1.5". Its internal game-type name is "Camelot". Its TOC Interface number is **16001**, and the suffix `_Forever.toc` is an alias of `_Camelot.toc`. Midnight's "addon disarmament" and "secrets" restrictions are active in Forever too. See the packaging section for sources.

---

## Q1. Best practice for static data: Lua files listed in the .toc vs SavedVariables, and how big data addons structure their data

### Takeaway
Ship static data as plain `.lua` files listed in the TOC (or a separate LoadOnDemand data addon). SavedVariables are for per-account or per-character user state that the client writes to `WTF\`, never for shipped data. Big data addons use three patterns:
- **Plain table files:** LoonBestInSlot, one Lua file per spec.
- **Data held as one long string:** Questie's per-flavour DB files assign `[[return {...}]]` to a field and run it through `loadstring` later.
- **Experimental TOC-metadata store:** QuestieDB keeps data in `## X-` TOC lines read with `C_AddOns.GetAddOnMetadata`.

### Cited Findings
- **SavedVariables location:** `## SavedVariables:` saves the listed globals to `WTF\[account]\SavedVariables\MyAddOn.lua`. `## SavedVariablesPerCharacter:` saves to `WTF\[account]\[server]\[character]\SavedVariables\MyAddOn.lua`. `## LoadSavedVariablesFirst: 1` loads them before the addon's scripts. — [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- **SavedVariables timing:** By default they load after the last file in the TOC. `ADDON_LOADED` "Fires when each AddOn finishes loading, including all files and saved variables" and is "the earliest time for an AddOn to read its saved variables". There is a `SAVED_VARIABLES_TOO_LARGE` event that "Fires when the client runs out of memory while attempting to load saved variables". — [Warcraft Wiki: AddOn loading process](https://warcraft.wiki.gg/wiki/AddOn_loading_process)
- **File loading rules:** Lua and XML files load in TOC order, top to bottom. Media files don't need listing. The folder name must match the TOC name (`Interface\AddOns\AddOnName\AddOnName.toc`). The wiki recommends backslashes in paths. — [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- **LoonBestInSlot** (a BiS list addon) uses plain Lua data files:
  - Its TOC lists `DB\ItemSources.lua`, `DB\GemSources.lua`, `DB\EnchantSources.lua`, `DB\TierSources.lua` and `DB\LinkedItems.lua`, then `Guides\Guides.xml`, which includes one Lua file per class/spec (for example `Guides\MageFire.lua`).
  - `ItemSources.lua` is about 1.40 MB, one line per item: `[40727] = { Name = "Gnomish Gravity Well", SourceType = LBIS.L["Profession"], Source = ..., SourceLocation = "95705", SourceFaction = "B" },`.
  - Spec guide files are 36-54 KB each and are written as function calls such as `LBIS:AddGem(spec0, "95347", "5", "True") --Sinister Primal Diamond`, with `LBIS:RegisterSpec(...)` per phase.
  - Only user settings go in SavedVariables (`LBISServerSettings`, and `LBISSettings` per character).
  - Sources: [LoonBestInSlot TOC](https://raw.githubusercontent.com/lgallucci/LoonBestInSlot/master_mop/LoonBestInSlot/LoonBestInSlot.toc), [ItemSources.lua](https://raw.githubusercontent.com/lgallucci/LoonBestInSlot/master_mop/LoonBestInSlot/DB/ItemSources.lua), [MageFire.lua](https://raw.githubusercontent.com/lgallucci/LoonBestInSlot/master_mop/LoonBestInSlot/Guides/MageFire.lua), [repo tree](https://github.com/lgallucci/LoonBestInSlot/tree/master_mop) (file sizes from the GitHub API tree listing, fetched 2026-11-22).
- **Questie** split its database into a separate addon, **QuestieDB**:
  - The Questie TOC declares `## OptionalDeps: QuestieDB, ...` and `## X-QuestieDB-Contract: 4`.
  - Settings go in `## SavedVariables: QuestieConfig, QuestieProfilerEnabled` and `## SavedVariablesPerCharacter: QuestieConfigCharacter`.
  - Sources: [Questie_Forever.toc](https://raw.githubusercontent.com/Questie/Questie/master/Questie_Forever.toc), [Questie/QuestieDB repo](https://github.com/Questie/QuestieDB)
- **QuestieDB's raw data files** are large:
  - Classic/Forever: `data/Forever/foreverItemDB.lua` is 2.18 MB, `foreverNpcDB.lua` 2.03 MB, `foreverObjectDB.lua` 1.01 MB and `foreverQuestDB.lua` 1.06 MB.
  - MoP: `mopItemDB.lua` is 10.2 MB and `mopNpcDB.lua` 10.6 MB.
  - Source: [QuestieDB repo](https://github.com/Questie/QuestieDB) (sizes from the GitHub API tree, 2026-11-22)
- **The item DB is a string literal of Lua source, not a live table.** It defines a key map, then the data as one long string:
  ```lua
  QuestieDB.itemKeys = { ['name'] = 1, ['npcDrops'] = 2, ... ['itemLevel'] = 9, ['requiredLevel'] = 10, ... }
  QuestieDB.itemData = [[return {
  [25] = {'Worn Shortsword',nil,nil,nil,nil,nil,nil,nil,2,1,0,2,7},
  [35] = {'Bent Staff',nil,nil,nil,nil,nil,nil,nil,2,1,0,2,10},
  ...
  ```
  Records are positional arrays, with field names mapped to indexes once, and the header reads `-- AUTO GENERATED FILE! DO NOT EDIT!`. — [classicItemDB.lua](https://raw.githubusercontent.com/Questie/QuestieDB/master/data/Classic/classicItemDB.lua)
- **QuestieDB's design note (ADR 0001)** describes a newer "Baked" mode:
  - Entity fields are stored as `## X-<id>-<field>` lines in a generated `.toc` and read with `C_AddOns.GetAddOnMetadata`, "rather than compiled into a binary blob held in SavedVariables. TOC metadata lives in client-side storage rather than the Lua heap, so no value materialises until a getter decodes it".
  - It rejected plain Lua data files because "the client parses and materialises the whole table into the Lua heap regardless of how little of it is used".
  - The earlier approach was a "binary compiler" that recompiled at login (the "recompile-at-login cost").
  - Its own warning: generated TOCs are "20.4 MB (Vanilla) to 84.5 MB (Mists). In-client parse time and metadata memory at that scale is an unvalidated risk and gates this decision."
  - Source: [ADR 0001](https://raw.githubusercontent.com/Questie/QuestieDB/master/docs/adr/0001-toc-metadata-as-entity-storage.md)
- **QuestieDB has two modes** (README):
  - **Source mode** (committed `QuestieDB.toc`) reads raw data files.
  - **Baked mode** (generated `QuestieDB_Vanilla.toc` and so on) reads "CBOR rows and tables in the TOC metadata store".
  - "The client searches for flavour-suffixed TOCs first and falls back to `QuestieDB.toc` only if none are found... a generated artifact wins simply by existing."
  - Source: [QuestieDB README](https://github.com/Questie/QuestieDB)
- **Questie embeds LibDeflate** (`Libs/LibDeflate/LibDeflate.lua`, 120 KB). QuestieDB's baked pipeline benchmarks "zlib + base64" and plain "base64" encodings of CBOR data. — [Questie repo](https://github.com/Questie/Questie), [QuestieDB client-metadata-probes.md](https://github.com/Questie/QuestieDB/blob/master/docs/client-metadata-probes.md)

### Inferences
- **Use plain Lua files for this addon.** At a few hundred KB of rankings, plain Lua data files listed in the TOC are the conventional, low-risk choice, the same model as LoonBestInSlot. QuestieDB's TOC-metadata technique solves a problem two orders of magnitude larger (20-85 MB) and is self-described as experimental. It isn't worth it here.
- **Recommended layout.** Declare `## SavedVariables: ForeverGearRankDB` (settings) and optionally `## SavedVariablesPerCharacter: ...` (chosen spec override). Put generated rankings in `Data\*.lua` files listed in the TOC. Never ship rankings through SavedVariables: the client overwrites that file on logout, and it lives under `WTF\`, not the addon folder.
- **Use the Questie-style string trick for lazy decoding.** Store each class/spec block as a long string and run `loadstring` on it, or parse a compact string, only for the player's own class. This keeps the Lua heap down to roughly 1/9 of the data, since there are 9 classes in 1-60.
- **No competitor surveyed embeds rankings like this.** ForeverGear (CurseForge, updated 2026-11-22) does "GearScore-style item evaluation" with per-class/spec stat weights computed at runtime, not a precomputed ranked list. The user's addon would be differentiated by shipping the site's actual top-3 lists. — [ForeverGear on CurseForge](https://www.curseforge.com/wow/addons/forevergear)

### Gaps
- I didn't inspect AtlasLoot Classic, pfQuest, Pawn, ItemRack or Narcissus. The GitHub repository search for AtlasLootClassic, pfQuest and Pawn returned no results through the unauthenticated API.
- From memory, not verified in this session:
  - Pawn ships scales as "scale tag" strings, for example `( Pawn: v1: "Name": Strength=1.0, ... )`, plus Lua tables.
  - AtlasLoot splits data into LoadOnDemand modules per expansion.

---

## Q2. Size and performance limits: Lua constant limits, splitting, memory footprint, load time, compact encoding, LoadOnDemand, lazy decoding

### Takeaway
WoW's Lua is 5.1-based. QuestieDB tests the Forever flavour with `lua5.1`. The hard compile-time limits are per function, not per file:

| Limit | Value |
| --- | --- |
| Unique constants per function | 262,143 (2^18 - 1), error "constant table overflow" |
| Registers per function | 250 (MAXSTACK), error "function or expression too complex" |
| Local variables per function | 200 |
| Upvalues per function | 60 |
| Nested calls and parser nesting depth | 200 (LUAI_MAXCCALLS) |

The user's dataset (about 73k ID references, under 15k unique IDs) fits comfortably even in one file. Splitting per class is still worthwhile, for lazy loading and memory.

### Cited Findings
- **Constant limit.** Lua 5.1 `lopcodes.h`: `SIZE_Bx = SIZE_C + SIZE_B` (9 + 9 = 18 bits) and `MAXARG_Bx = (1<<SIZE_Bx)-1` = 262,143. `lparser.c` and `lcode.c` raise `"constant table overflow"` when a function's constant count exceeds `MAXARG_Bx`. `MAXINDEXRK` = 255 (constants 0-255 can be used directly as RK operands; higher ones need a `LOADK`). — [Lua 5.1 lopcodes.h](https://www.lua.org/source/5.1/lopcodes.h.html), [lparser.c](https://www.lua.org/source/5.1/lparser.c.html), [lcode.c](https://www.lua.org/source/5.1/lcode.c.html)
- **Register limit.** `llimits.h`: `MAXSTACK 250`. `lcode.c` raises `"function or expression too complex"` when a function needs 250 or more registers. — [llimits.h](https://www.lua.org/source/5.1/llimits.h.html), [lcode.c](https://www.lua.org/source/5.1/lcode.c.html)
- **Other parser limits.** `luaconf.h`: `LUAI_MAXVARS 200` (local variables per function), `LUAI_MAXUPVALUES 60` and `LUAI_MAXCCALLS 200` (nested C calls and parser nesting depth). — [luaconf.h](https://www.lua.org/source/5.1/luaconf.h.html)
- **Table constructors.** `LFIELDS_PER_FLUSH 50`: array items are flushed to the table every 50 elements, so long array lists don't exhaust registers. The item count in a constructor is limited only by `MAX_INT` ("items in a constructor"). — [lopcodes.h](https://www.lua.org/source/5.1/lopcodes.h.html), [lparser.c](https://www.lua.org/source/5.1/lparser.c.html)
- **Splitting advice from the Lua mailing list:**
  - "2^18 is the limit per function, not per file". Each file's main chunk is its own function.
  - "The usual solution for this is to divide your data into functions."
  - One user hit "constant table overflow" deserialising a large table and fixed it by cutting entries to about 55,000.
  - Sources: [lua-l 2008-02](https://lua-users.org/lists/lua-l/2008-02/msg00256.html), [lua-l 2009-08](https://lua-users.org/lists/lua-l/2009-08/msg00109.html), [lua-l 2011-06](https://lua-users.org/lists/lua-l/2011-06/msg01021.html)
- **Lua 5.1 for Forever.** QuestieDB's Forever docs run tests with `lua5.1 test.lua --flavor=Forever` and require "another Lua 5.1-compatible interpreter". The Patch 1.60.1 notes mention only one Lua change: the recently added "require functionality" was renamed to "import". — [QuestieDB docs/forever.md](https://github.com/Questie/QuestieDB/blob/master/docs/forever.md), [Patch 1.60.1 API notes](https://warcraft.wiki.gg/wiki/Patch_1.60.1/API_changes/notes)
- **TOC line length.** The game reads only the first 1,024 characters of each TOC line and silently ignores the rest. QuestieDB's in-client probe measured "the truncation boundary is exactly 1,023 line bytes on build 69109". It also found "the client trims edge whitespace from metadata values". — [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format), [QuestieDB client-metadata-probes.md](https://github.com/Questie/QuestieDB/blob/master/docs/client-metadata-probes.md)
- **Measured in-client costs (QuestieDB, Classic-era data, item count 14,899, close to the user's 15k items):**
  - Building a name index took 91.5 ms for 14,899 items (6.1 µs each) and 45.9 ms for 10,122 NPCs.
  - The Object index build grew the Lua heap by 2,262 KB.
  - First-touch decode of `name` for all 4,257 quests took 15.6 ms. A table field (`startedBy`) took 38.6 ms.
  - Decoding 690 KB of CBOR took 8.8 ms. The full pipeline (base64 only) took 11.0 ms, or 12.4 ms with zlib + base64.
  - Sources: [client-metadata-probes.md](https://github.com/Questie/QuestieDB/blob/master/docs/client-metadata-probes.md), [read-performance.md](https://github.com/Questie/QuestieDB/blob/master/docs/read-performance.md)
- **QuestieDB memory figures:**
  - Materialising spawn, waypoint and objective tables for all entities came to about 24.2 MB (`Npc.spawns` 10.5 MB, `Object.spawns` 8.0-8.6 MB).
  - Reading `startedBy` with `loadstring("return " .. value)` gave 5.45 MB.
  - Per-addon memory is attributed with `GetAddOnMemoryUsage`.
  - Source: [read-performance.md](https://github.com/Questie/QuestieDB/blob/master/docs/read-performance.md)
- **LoadOnDemand:**
  - `## LoadOnDemand: 1` delays loading until `C_AddOns.LoadAddOn` is called.
  - `## LoadWith:` lists addons whose loading triggers this one, and makes it behave as LoadOnDemand.
  - `## Dependencies:` (alias `RequiredDeps`) and `## OptionalDeps:` control order.
  - Sources: [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format), [Warcraft Wiki: AddOn loading process](https://warcraft.wiki.gg/wiki/AddOn_loading_process) ("LoadOnDemand AddOns might trigger part-way or after all steps have finished")
- **TOC path variables.** File paths can use `[Family]`, `[Game]`, `[TextLocale]` and `[RegionalTextLocale]` (regional locale only in Midnight 12.1.7 and Forever). Inline directives such as `[AllowLoadGameType classic]` can go at the end of a TOC line. — [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format)

### Inferences (sizing for the user's dataset; my arithmetic, not sourced)
- **Data volume:**
  - 28 specs x 51 levels (10-60) x about 17 slots x 3 items is about 72,800 item-ID references.
  - Stat weights: 28 x 51 x about 15 stats is about 21,400 numbers.
  - Lua deduplicates constants within a function. Unique constants are at most about 15k item IDs, plus a few thousand distinct weight values, plus slot keys, so well under 262,143 even in one file.
- **On-disk size:** As plain Lua with one line per spec-level, about 6-7 bytes per ID reference, rankings come to roughly 0.5 MB and weights to 0.1-0.2 MB.
- **Skip item names.** Use the client's own item APIs at display time instead of shipping a name table. Item names would add about 15k x 25 bytes, roughly 0.4 MB, if wanted for offline display.
- **Heap cost depends on the data shape:**
  - Fully materialising nested tables (24k three-element slot tables plus 1.4k spec-level tables) would cost roughly 2-4 MB of Lua heap on 64-bit Lua 5.1. That's acceptable, but wasteful when the player only needs their own spec.
  - A compact layout is better. Use one string per spec-level, for example `"HEAD=12345,23456,34567;NECK=...;"`, or one string per class/spec covering all levels. Decode only the player's current spec and level on demand and cache the result. The heap then stays in the low hundreds of KB.
- **Recommended file layout:**
  ```
  ForeverGearRank\
    ForeverGearRank.toc        (## Interface: 16001)
    Core.lua                   (namespace, events, decode helpers)
    Data\Meta.lua              (data version stamp, slot map, spec list)
    Data\Weights.lua           (per spec/level stat weights)
    Data\Rank_Warrior.lua ...  (one file per class: 9 files)
    UI.lua
  ```
- **When to add LoadOnDemand:** Per-class LoadOnDemand sub-addons (`ForeverGearRank_Data_Warrior` with `## LoadOnDemand: 1`, loaded via `C_AddOns.LoadAddOn` after `PLAYER_LOGIN` based on `UnitClass("player")`) only pay off if the data grows past a few MB. At about 0.7 MB total, a single addon with lazy string decoding is simpler, and every user sees one folder.
- **Keep each data file's main chunk simple.** Use one big table constructor or a sequence of assignments, not thousands of `local` declarations, to stay clear of the 200-locals and 250-register limits. LoonBestInSlot's guides hold up to about 54 KB of `LBIS:AddGem(...)`-style calls per file.

### Gaps
- I found no official Blizzard number for login-time parse cost per MB of Lua. QuestieDB says the startup cost of large TOCs "is still unmeasured".

---

## Q3. Is there a total addon size or memory limit enforced by the client?

### Takeaway
I found no documented hard cap on addon folder size or Lua memory. The enforced limits are:
- **Execution-time watchdogs.** The historic "script ran too long" error, and on current clients "Insecure scripts exceeded execution limit for addon X", observed in combat.
- **SavedVariables memory.** The client fires `SAVED_VARIABLES_TOO_LARGE` when it runs out of memory loading saved variables.

Memory is reported, not capped, through `UpdateAddOnMemoryUsage` and `GetAddOnMemoryUsage`.

### Cited Findings
- **SavedVariables memory event.** `SAVED_VARIABLES_TOO_LARGE` "Fires when the client runs out of memory while attempting to load saved variables, after ADDON_LOADED". Usually "the client displays a popup". This is the only memory-related event on the loading-process page. — [Warcraft Wiki: AddOn loading process](https://warcraft.wiki.gg/wiki/AddOn_loading_process)
- **Memory reporting.** `mem = GetAddOnMemoryUsage(name)` returns "Memory usage of the addon in kilobytes". It returns a cached value, so call `UpdateAddOnMemoryUsage()` first. It is "AllowedWhenUntainted". Since 10.1.0 it errors when a secure Blizzard addon is queried. — [Warcraft Wiki: API GetAddOnMemoryUsage](https://warcraft.wiki.gg/wiki/API_GetAddOnMemoryUsage)
- **Current watchdog error.** "Insecure scripts exceeded execution limit for addon TradeSkillMaster" was reported on Classic Era 1.159.9 (2026-08-03), in raids when combat starts. No Blizzard reply and no ms value given. — [Blizzard forums](https://us.forums.blizzard.com/en/wow/t/insecure-scripts-exceeded-execution-limit-for-addon/2332561)
- **Historic "script ran too long" (anecdotal):**
  - One user's testing put it at "anything over about 100 milliseconds" and found it varies by machine.
  - Others saw it on entering the game with big on-demand addons, and split packages to avoid it.
  - Sources: [WoWInterface thread](https://wowinterface.com/forums/showthread.php?p=337647), [WoWInterface thread](https://wowinterface.com/forums/showthread.php?p=270644), [Blizzard forums "Script ran too long - too sensitive?"](https://us.forums.blizzard.com/en/wow/t/script-ran-too-long-too-sensitive/1558329)
- **Policy on performance.** Blizzard reserves the right to act on add-ons that "negatively impact World of Warcraft realms or other players", with examples including "unnecessary disk loading" and "slow frame rates". — [Blizzard UI Add-On Development Policy (forum copy)](https://us.forums.blizzard.com/en/wow/t/ui-add-on-development-policy/24534)
- **Forever inherits Midnight's restrictions:** "The addon disarmament changes introduced in Midnight, including secrets, will also be active in Forever". `GetFrameStrata` can return a secret value, and some GUIDs have obfuscated server and spawn IDs. — [Warcraft Wiki: Patch 1.60.1 API changes](https://warcraft.wiki.gg/wiki/Patch_1.60.1/API_changes/notes)

### Inferences
- At under 1 MB of data, file loading at login should cost a few ms. QuestieDB decodes 690 KB of CBOR in about 9 ms and indexes 15k items in about 92 ms in-client.
- Do heavy work, such as decoding a spec's rankings or scanning bags, outside combat and in small batches, for example per `PLAYER_EQUIPMENT_CHANGED` or when the UI opens. Use `C_Timer.After` to spread work over frames if needed. That keeps the addon well under any watchdog.

### Gaps
- No official ms value for the execution limit, and no official memory cap, could be found.
- I don't know whether Midnight-style "secrets" restrict reading the player's own equipped item links (for example `GetInventoryItemLink("player", slot)`) in Forever. This is unverified and important to test in-client. It most likely affects combat and unit data, not own-inventory inspection out of combat.

---

## Q4. Is shipping item IDs and names plus your own rankings OK under Blizzard's policy and ToS?

### Takeaway
Yes, as long as the addon is free, its code is readable (no obfuscation), it has no in-game ads or donation requests, and it follows the ToU and EULA. Shipping item IDs and names is standard practice: Questie ships tens of MB of item, NPC and quest names, and LoonBestInSlot ships item names and Wowhead-derived BiS lists. Your own computed rankings are your own content.

### Cited Findings
- **The policy's eight rules** (released 2009-03-20, enforced from 2009-05-19, reposted by Kaivax on 2018-11-19):
  1. "Add-ons must be free of charge." Paid premium versions, download fees and charges for related services are prohibited.
  2. "Add-on code must be completely visible": not "hidden or obfuscated", and "freely accessible to and viewable by the general public".
  3. "Add-ons must not negatively impact World of Warcraft realms or other players", for example through excessive chat, unnecessary disk loading or slow frame rates.
  4. "Add-ons may not include advertisements" for "any goods or services".
  5. "Add-ons may not solicit donations." Donation requests belong on the website or distribution site, not in game.
  6. "Add-ons must not contain offensive or objectionable material" (ESRB "T").
  7. "Add-ons must abide by World of Warcraft ToU and EULA."
  8. "Blizzard Entertainment has the right to disable add-on functionality as it sees fit."
  - Source: [Blizzard forums: UI Add-On Development Policy](https://us.forums.blizzard.com/en/wow/t/ui-add-on-development-policy/24534)
- **Policy history.** Reporting from 2009 confirms the free-of-charge and no-obfuscation rules. — [Engadget 2009](https://www.engadget.com/2009/03/20/new-add-on-policy-makes-selling-add-ons-against-the-rules/)
- **Gray area.** A 2011 column noted that the policy covers the addon's code, but "the information fed to the addon is not mentioned". — [AOL/WoW Insider "The Lawbringer"](https://www.aol.com/news/2011-09-30-the-lawbringer-paying-for-addons-and-the-spirit-of-the-tos.html)
- **Recent precedent.** Wowhead covered Mythic Dungeon Tools putting dungeon data behind a subscriber paywall, an example of community controversy around paid data. — [Wowhead](https://www.wowhead.com/news=320230/mythic-dungeon-tools-paywalled-dungeon-data-available-to-subscribers-only)
- **Industry practice.** Questie ships item names in `data/*/…ItemDB.lua`. LoonBestInSlot ships item names, sources and Wowhead guide URLs. Both are distributed openly on GitHub and CurseForge. — [QuestieDB](https://github.com/Questie/QuestieDB), [LoonBestInSlot](https://github.com/lgallucci/LoonBestInSlot)

### Inferences
- **Compressed or encoded data strings** are data, not code, so they don't breach rule 2. Still, publish the generator script and the source JSON, or at least keep a human-readable format such as `"12345,23456,34567"`, to stay clearly within the spirit of "completely visible". Avoid opaque binary blobs unless the decoder is plain Lua in the addon.
- **Promoting the website.** A plain `## X-Website:` TOC field or an "About" line crediting the site is common and low risk. Avoid in-game pop-ups promoting the site, and never put a donation or Patreon link in-game (rule 5). Treat anything resembling an ad (rule 4) cautiously.
- **Data provenance.** If the ~15k-item stat data came from third-party databases (Wowhead, cmangos-style DBs), check their licences for redistribution. Item IDs and names themselves come from the game client. Item stats can usually be read in-client instead of shipped.

### Gaps
- I couldn't retrieve Blizzard's own (non-forum) policy page. Warcraft Wiki URLs `UI_Add-On_Development_Policy` and `AddOn_policy` returned 404. I found no revision newer than the 2018 forum repost, and no Forever-specific addon policy.
- Not a legal opinion. I didn't review the current Blizzard EULA text.

---

## Q5. Data generation pipeline examples (script-generated Lua) and version stamping

### Takeaway
The big data addons all generate their Lua data offline:
- Questie and QuestieDB use Lua 5.1 generators, Python and JS scrapers, and an `slpp` (Lua-table parser) tool, all kept outside the package.
- LoonBestInSlot uses a C#/.NET "AddonManager" desktop tool that the `.pkgmeta` excludes.

Output is one record per line keyed by ID, marked as auto-generated, and stamped with a version or "contract" number checked by the consumer.

### Cited Findings
- **Questie's tooling folder** is named `ExternalScripts(DONOTINCLUDEINRELEASE)/`. It holds `scraper/item`, `scraper/npc`, `scraper/quest`, `merger/item`, `DBCDumper`, `MapIdExporter`, `slpp` and `questXp`. — [Questie repo tree](https://github.com/Questie/Questie) (GitHub API tree, 2026-11-22)
- **QuestieDB generates its own TOCs and data.** The TOC header reads `# GENERATED by \`lua generate.lua toc\`, and COMMITTED.`, with stamps `## Version: 1.1.4`, `## X-Contract-Version: 4` and `## X-Mode: source`. The consumer (Questie) declares `## X-QuestieDB-Contract: 4`. `generate.lua Forever` writes `QuestieDB_Forever.toc`. Generating Mists takes "several minutes and up to a couple of gigabytes of memory". — [QuestieDB.toc](https://raw.githubusercontent.com/Questie/QuestieDB/master/QuestieDB.toc), [Questie_Forever.toc](https://raw.githubusercontent.com/Questie/Questie/master/Questie_Forever.toc), [QuestieDB docs/forever.md](https://github.com/Questie/QuestieDB/blob/master/docs/forever.md), [QuestieDB README](https://github.com/Questie/QuestieDB)
- **Generated file format.** `-- AUTO GENERATED FILE! DO NOT EDIT!`, then a field-key map, then `[itemID] = {positional fields},` one per line. — [classicItemDB.lua](https://raw.githubusercontent.com/Questie/QuestieDB/master/data/Classic/classicItemDB.lua)
- **QuestieDB release metadata.** A `release.json` per release records `version`, `producerCommit` (the full source SHA), `changelog` and `artifacts` (`file`, `sha256`, `bytes`). — [QuestieDB docs/release-format.md](https://github.com/Questie/QuestieDB/blob/master/docs/release-format.md)
- **LoonBestInSlot's generator** is a .NET solution (`AddonManager.sln`, `.cs`, `.csproj` and `.axaml` files) that produces the Lua guides and sources. `.pkgmeta` ignores `AddonManager.sln` and `AddonManager`, and uses `move-folders: LoonBestInSlot/LoonBestInSlot LoonBestInSlot` so the shipped folder is just the addon. — [LoonBestInSlot .pkgmeta](https://raw.githubusercontent.com/lgallucci/LoonBestInSlot/master_mop/.pkgmeta), [repo tree](https://github.com/lgallucci/LoonBestInSlot/tree/master_mop)
- **Packager keyword substitution.** `@project-version@` (from git tags), `@file-revision@`, `@file-hash@` and `@build-date-iso@` are replaced at package time. `@do-not-package@` blocks are stripped. — [BigWigsMods/packager README](https://github.com/BigWigsMods/packager/blob/master/README.md)

### Inferences
Suggested pipeline for the user, a Node or Python script beside the site:
1. Read the site's Gear Finder JSON.
2. Emit `Data\Meta.lua`:
   ```lua
   -- AUTO GENERATED FROM gearfinder.json; DO NOT EDIT
   local _, ns = ...
   ns.DATA_VERSION = "2026-11-22"
   ns.DATA_HASH = "<sha256 of JSON>"
   ns.SLOTS = {"HEAD","NECK",...}
   ```
3. Emit one file per class:
   ```lua
   local _, ns = ...
   ns.R = ns.R or {}
   ns.R["MAGE_FIRE"] = {
   [10]="1=12345,23456,34567;2=...",
   ...
   [60]="..." }
   ```
   The `...` vararg gives each file the addon's private namespace table, so no globals are needed.
4. Keep the script and JSON in the repo, ignored by `.pkgmeta`, and set `## Version: @project-version@` in the TOC.
5. Show `DATA_VERSION` in the addon UI so users can tell whether their data matches the website.

### Gaps
- I didn't find a Python or Node example from Pawn or AtlasLoot, which weren't inspected.

---

## Q6. Packaging and distribution: zip structure, CurseForge, Wago, GitHub Releases, BigWigsMods/packager, .pkgmeta, multi-TOC, manual install

### Takeaway
The zip's top-level folder must be the addon folder, whose name matches its `.toc`. For Forever:
- Ship `## Interface: 16001`, via a plain TOC or `AddonName_Forever.toc`. Comma-separated Interface lists such as `## Interface: 16001, 11509` can cover more clients in one TOC.
- Automate releases with `BigWigsMods/packager@v2` on git tags. It uploads to CurseForge, Wago, WoWInterface and GitHub Releases using the `X-Curse-Project-ID` and `X-Wago-ID` TOC fields and the `CF_API_TOKEN`, `WAGO_API_TOKEN`, `WOWI_API_TOKEN` and `GH_API_TOKEN` secrets.

### Cited Findings
- **Interface numbers and TOC lookup:**
  - Format: `## Interface: 120105`. Multiple comma-separated values have been allowed since Patch 10.2.7.
  - Current values: Midnight 120105, Mists 50504, Cata 40402, Wrath 30405, TBC 20506, **Forever 16001**, Vanilla 11509.
  - Client-specific suffixes include `_Forever.toc`/`_Camelot.toc`, `_Vanilla.toc`, `_TBC.toc` and so on. The family suffix `_Mainline.toc` covers Standard, **Forever**, Camelot, Plunderstorm and WoWHack; `_Classic.toc` covers Vanilla through Mists.
  - Lookup priority is specific suffix, then family suffix, then plain `AddOnName.toc`.
  - The wiki recommends comma-separated Interface values or inline directives over game-specific TOC files where possible.
  - Source: [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- **Forever specifics.** "Forever is now accepted as an alias for Camelot in TOC file suffixes (e.g. `MyAddon_Forever.toc`)", and also in the `[Game]` variable and game-type folder lookup. Forever and Midnight are two game types in the Mainline family. "Camelot" is "to be renamed before launch", so the game type name may change. — [Warcraft Wiki: Patch 1.60.1 API changes](https://warcraft.wiki.gg/wiki/Patch_1.60.1/API_changes/notes)
- **Questie's per-client TOCs.** Questie ships `Questie_Forever.toc` (Interface 16001), `_Vanilla`, `_TBC`, `_Wrath`, `_Cata` and `_Mists` TOCs, plus a fallback `Questie.toc` with `## Interface: 00000` that loads only `Modules\GameVersionError.lua` to show "game client not supported". — [Questie_Forever.toc](https://raw.githubusercontent.com/Questie/Questie/master/Questie_Forever.toc), [Questie.toc](https://raw.githubusercontent.com/Questie/Questie/master/Questie.toc)
- **QuestieDB's single TOC** uses one comma-separated line: `## Interface: 11508, 11509, 20506, 30405, 38000, 38001, 38002, 40402, 50503, 50504, 16001`. — [QuestieDB.toc](https://raw.githubusercontent.com/Questie/QuestieDB/master/QuestieDB.toc)
- **Other TOC fields:**
  - `## Version:` shows in the AddOn List tooltip.
  - `X-` custom fields are readable via `C_AddOns.GetAddOnMetadata`.
  - `## IconTexture:` and `## Category:` affect the AddOn List.
  - `AddonCompartmentFunc` (Midnight and Forever only) adds a compartment dropdown entry.
  - New addons are detected on `/reload`, but renaming or deleting a loaded TOC needs a full restart.
  - Source: [Warcraft Wiki: TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- **How BigWigsMods/packager works:**
  - The action is `BigWigsMods/packager@v2` with an `args:` input.
  - It copies files into `.release`, fetches externals, applies `move-folders` and zips the result, named by default `{package-name}-{project-version}{nolib}{classic}`.
  - It uploads to CurseForge, WoWInterface, Wago and GitHub Releases.
  - Secrets: `CF_API_TOKEN`, `WAGO_API_TOKEN`, `GH_API_TOKEN` and `WOWI_API_TOKEN`. They can also come from a `.env` file.
  - Project IDs come from `## X-Curse-Project-ID: 1234` and `## X-Wago-ID: he54k6bL` in the TOC, or the `-p`/`-a`/`-w` flags.
  - It detects game versions from a multi-value `## Interface:` line, from multiple TOCs, or from `## Interface-[Type]` lines. With `enable-toc-creation: yes` or `-S`, it generates `MyAddon_Vanilla.toc` and similar files.
  - Source: [BigWigsMods/packager README](https://github.com/BigWigsMods/packager/blob/master/README.md)
- **.pkgmeta keys:** `package-as`, `ignore`, `externals` (git, svn, hg or zip), `move-folders`, `enable-nolib-creation` (default no) and `manual-changelog`. — [packager README](https://github.com/BigWigsMods/packager/blob/master/README.md), [LoonBestInSlot .pkgmeta](https://raw.githubusercontent.com/lgallucci/LoonBestInSlot/master_mop/.pkgmeta)
- **Older secret names.** LoonBestInSlot's workflow uses older names (`CF_API_KEY`, `GITHUB_OAUTH`) with `BigWigsMods/packager@master`. The current README names `CF_API_TOKEN` and `GH_API_TOKEN`. Follow the README. — [LoonBestInSlot main.yml](https://raw.githubusercontent.com/lgallucci/LoonBestInSlot/master_mop/.github/workflows/main.yml) vs [packager README](https://github.com/BigWigsMods/packager/blob/master/README.md)
- **Forever install folder (conflicting reports):**
  - ForeverGear's CurseForge page says to extract to `World of Warcraft/_classic_beta_/Interface/AddOns/ForeverGear/`.
  - A Gamertag blog guide says `_forever_`.
  - Many CurseForge pages show "Interface: 16001" or the "Forever" game-version flavour (for example ForeverGear on game version 1.60.1).
  - Sources: [ForeverGear CurseForge](https://www.curseforge.com/wow/addons/forevergear), [Gamertag Mythras guide](https://gamertagmythras.com/blog/world-of-warcraft/wow-forever-addons-guide), [Macro Manager Forever](https://www.curseforge.com/wow/addons/macro-manager-forever)

### Inferences
- **Zip structure:**
  ```
  ForeverGearRank-1.0.0.zip
  └── ForeverGearRank\
      ├── ForeverGearRank.toc
      ├── Core.lua
      ├── UI.lua
      └── Data\Meta.lua, Weights.lua, Rank_*.lua
  ```
  The user unzips into `<WoW install>\<forever client folder>\Interface\AddOns\`, so the path is `...\Interface\AddOns\ForeverGearRank\ForeverGearRank.toc`. Common user error: a nested `ForeverGearRank-1.0.0\ForeverGearRank\` folder (GitHub "Source code" zips do this). Tell users to download the packaged release asset, not the source zip.
- **Example TOC:**
  ```
  ## Interface: 16001
  ## Title: Forever Gear Rank
  ## Notes: Shows where your equipped gear ranks vs WoW Forever Toolset lists
  ## Version: @project-version@
  ## Category: Items
  ## SavedVariables: ForeverGearRankDB
  ## IconTexture: Interface\Icons\INV_Chest_Plate06
  ## X-Website: <site URL>
  ## X-Curse-Project-ID: <id>
  ## X-Wago-ID: <id>

  Core.lua
  Data\Meta.lua
  Data\Weights.lua
  Data\Rank_Druid.lua
  ...
  UI.lua
  ```
  Because Forever is Mainline-family, a plain TOC at 16001 is enough. Add `_Forever.toc` only if the same repo also targets Vanilla or Anniversary with different files. Also expect the internal "Camelot" name to change, and re-check the Interface number at each Forever patch.
- **Minimal workflow:** `.github/workflows/release.yml` triggers on `push: tags: ['*']`, then runs `actions/checkout@v4` with `fetch-depth: 0`, then `BigWigsMods/packager@v2` with `env: CF_API_TOKEN, WAGO_API_TOKEN, GH_API_TOKEN`. If only GitHub Releases is needed, `GH_API_TOKEN` alone suffices. In `.pkgmeta`, set `package-as: ForeverGearRank` and `ignore: [scripts, data-src, README.md]`.
- **Distribution channels:** CurseForge (the CurseForge app) and Wago (WowUp/Wago app) are where Forever players already look. GitHub Releases is useful for manual install and for WowUp's GitHub source. The website can link straight to the GitHub release zip.

### Gaps
- The exact Forever install folder (`_classic_beta_` vs `_forever_`, or something else at launch) is unverified, with conflicting sources. It needs confirming on a live install.
- I didn't verify whether CurseForge and Wago expose "Forever" as a distinct game-version flavour that packager auto-detects from 16001. ForeverGear's page shows a "Forever" flavour and game version 1.60.1, which suggests yes.
- No full official packager workflow example was retrieved. The README points to its wiki for one.
