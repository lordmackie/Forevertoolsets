# WoW Forever addon development: example addons, starter templates, and an evaluation of Atraeau/WoW-Addons

Research date: 2026-11-22. Repository facts were checked against the GitHub API and raw files (api.github.com, raw.githubusercontent.com). Star counts and dates are as of that day.

## (A) Is https://github.com/Atraeau/WoW-Addons valid and usable for a beginner writing a WoW Forever addon?

### Takeaway
Yes, with one legal catch. The repo is real and active. It is the owner's own multi-addon development workspace aimed directly at WoW Forever (Interface 16001, `_Camelot.toc` suffix), not a fork, mirror or UI pack. It includes a scaffolder, deploy scripts for Windows and macOS, client-accurate Lua autocomplete definitions, and a generated API reference for the Forever client. Its small example addons (HelloForever, SpellDump, BTPCompatCheck) are clean, commented learning material, and King's Gambit's `ItemFit.lua` and `RealLoot.lua` read item stats and score them per spec, which is very close to the user's goal. The catch: **the repo has no top-level license**. You can read it and learn from it, but you cannot legally copy its code into your own published addon without the owner's permission. The one exception is WowBagSorter, which carries its own MIT license.

### Cited Findings

**What it is and whether it exists**
- Repo exists. Description: "WoW: Forever addon dev environment — multi-addon workspace with deploy/scaffold tooling and a generated API reference for the modern (12.0) client." `fork: false`, created 2026-09-20, last push 2026-11-21. 17 stars, 5 forks, 0 open issues, primary language Lua. Topics include `wow-forever`, `wow-addon`, `wow-api`. — [GitHub API: repos/Atraeau/WoW-Addons](https://api.github.com/repos/Atraeau/WoW-Addons)
- About 380 commits (the API's pagination reports 380 pages at 1 per page). Recent commits are dated 2026-11-21 ("Add protection warrior macros for WoW Forever"; "add SpellDump; drop BlizzThreatPlates"). A GitHub Actions bot rebuilds the simulator page. — [GitHub API: commits](https://api.github.com/repos/Atraeau/WoW-Addons/commits)
- One merged outside pull request (#1, by charles-hood, merged 2026-10-29) added `scripts/deploy.sh` for macOS/Linux and client-accurate luacheck globals, "Tested against a live Forever client on macOS." — [PR #1](https://github.com/Atraeau/WoW-Addons/pull/1)
- CI publishes GitHub pre-releases per addon, e.g. `KingsGambit-v0.8.0+261` on 2026-11-10 with a zip asset. — [Releases](https://github.com/Atraeau/WoW-Addons/releases)
- README: "A development environment for building **multiple** World of Warcraft addons against **WoW: Forever** (codename *Camelot*, product `wow_classic_beta`, **Interface `16001`** — a modern **12.0**-based engine), plus a generated reference for that client's whole API." — [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)
- Contents per the README and file tree:
  - `src/HelloForever`: an example addon produced by the scaffolder.
  - `src/WowBagSorter`: a bag sorter, "originally Classic 1.13; may need 12.0 fixes".
  - `src/KingsGambit`: a large raid-loot ledger with tests and a browser simulator.
  - `src/WowApiExport`: a dev tool that dumps the client's API docs.
  - `src/BTPCompatCheck`: an API probe.
  - `src/SpellDump`: dumps the spellbook and talents.
  - `scripts/`: build, deploy, scaffold and doc generators.
  - `types/WowForeverAPI.lua`: about 990 KB of Lua Language Server definitions.
  - `docs/api/`: generated API reference, "6,577 functions, 1,802 events, 792 types across 405 namespaces".
  - `macros/`: warrior macro notes.

  Sources: [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md), [git tree](https://api.github.com/repos/Atraeau/WoW-Addons/git/trees/HEAD?recursive=1)
- Live hosted API reference: https://atraeau.github.io/WoW-Addons/ (machine-readable `api.json` too). — [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)

**Which client it targets (TOC interface numbers)**
- Every addon `.toc` reads `## Interface: 16001`, both the base `.toc` and the `_Camelot.toc` (HelloForever, KingsGambit, SpellDump, WowApiExport, BTPCompatCheck). — e.g. [HelloForever.toc](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/HelloForever/HelloForever.toc), [KingsGambit.toc](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/KingsGambit/src/KingsGambit.toc), [SpellDump.toc](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/SpellDump/SpellDump.toc)
- Exception: `WowBagSorter.toc` (base) still reads `## Interface: 11303`, i.e. Classic 1.13.3 from 2020. Its `WowBagSorter_Camelot.toc` reads `16001`, so the Forever client loads the Camelot one. — [WowBagSorter.toc](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/WowBagSorter/WowBagSorter.toc), [WowBagSorter_Camelot.toc](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/WowBagSorter/WowBagSorter_Camelot.toc)
- Independent check, warcraft.wiki.gg "TOC format":
  - The current interface per game type is "Standard 120105 … Mists 50504 … TBC 20506 **Forever 16001** Vanilla 11509".
  - The game type `forever`/`camelot` uses TOC suffixes `AddOnName_Forever.toc` and `AddOnName_Camelot.toc`.
  - "The Camelot value may be changed to Forever in the future."
  - "Forever Patch 1.60.1 (2026-11-04): Includes all Modern changes up to 12.1.5. Added Camelot game type…"
  - Inline-directive example: `ForeverOnly.lua [AllowLoadGameType camelot][ExcludeLoadGameType standard, classic]`.

  So the repo's 16001 and `_Camelot` choices are correct for the current client. — [warcraft.wiki.gg TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- `wow-dev.config.json` sets `"flavorDir": "_forever_"`, `"product": "wowf"`, `"clientName": "World of Warcraft: Forever"`, `"interface": "16001"`, `"tocSuffix": "Camelot"`. The README's config table still says `_classic_beta_`, which is a small inconsistency between the docs and the config. — [wow-dev.config.json](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/wow-dev.config.json), [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)
- The README still lists `vendor/BlizzThreatPlates` as a patched third-party addon, but the latest commit message says "drop BlizzThreatPlates" and the tree no longer contains it. Only `vendor/forever-compat-patches.md` remains. — [commits](https://api.github.com/repos/Atraeau/WoW-Addons/commits), [git tree](https://api.github.com/repos/Atraeau/WoW-Addons/git/trees/HEAD?recursive=1)

**Useful Forever-specific knowledge in the repo**
- `vendor/forever-compat-patches.md` explains that Forever runs "the **modern (Midnight/12.0) engine** — removed legacy globals, `C_Spell`/`C_UnitAuras`, and **Secret Values** … while reporting a **Classic** project id and a Classic-era interface (`16001`)". Addons that detect "modern" from `WOW_PROJECT_ID` guess wrong. It recommends `issecretvalue ~= nil` as the probe for a modern engine. It also documents one-line patches for TidyPlates_ThreatPlates and ThreatClassic2. — [forever-compat-patches.md](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/vendor/forever-compat-patches.md)
- BTPCompatCheck lists old APIs as MISSING on this client (`UnitBuff`, `UnitDebuff`) and replacement APIs (`C_UnitAuras.GetBuffDataByIndex`, etc.). Its purpose is to ask "the RUNNING client which globals/methods exist, instead of trusting external assumptions about 'retail vs classic'". — [BTPCompatCheck/Core.lua](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/BTPCompatCheck/Core.lua)
- The README's linting section says an undefined-global warning flags "a function this client no longer has (`GetContainerItemInfo`, `UnitAura`, ...)". — [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)

**License and third-party code**
- The GitHub API reports `license: null`, and there is no LICENSE file at the repo root. — [GitHub API](https://api.github.com/repos/Atraeau/WoW-Addons), [git tree](https://api.github.com/repos/Atraeau/WoW-Addons/git/trees/HEAD?recursive=1)
- `src/WowBagSorter/License.txt` is MIT (Copyright 2020, the repo owner), and its TOC has `## X-License: MIT`. — [License.txt](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/WowBagSorter/License.txt)
- Third-party code currently in the repo is limited to `fengari-web.js` 0.1.4, a Lua VM written in JavaScript, used only by the KingsGambit browser simulator. It is documented as MIT-licensed, with an SRI hash to verify it byte for byte. — [simulator/vendor/README.md](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/KingsGambit/simulator/vendor/README.md)
- The compat-patches file quotes small excerpts and diffs of TidyPlates_ThreatPlates and ThreatClassic2 code. It does not redistribute those addons. — [forever-compat-patches.md](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/vendor/forever-compat-patches.md)

**Code quality and reusable pieces**
- HelloForever `Core.lua` is about 30 lines. It shows the `local addonName, ns = ...` namespace, SavedVariables, an event frame for `ADDON_LOADED`/`PLAYER_LOGIN`, and a slash command, all with comments. — [HelloForever/Core.lua](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/HelloForever/Core.lua)
- `scripts/new-addon.ps1` generates the base and `_Camelot` TOCs plus a `Core.lua` skeleton. Interface and suffix come from the config file. It is a PowerShell script, so on macOS you would need pwsh or to copy HelloForever by hand. `deploy.sh` covers deploying on macOS. — [new-addon.ps1](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/scripts/new-addon.ps1), [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)
- **Talent reading:** `SpellDump/Core.lua` dumps the talent tree two ways:
  - Modern: `C_ClassTalents.GetActiveConfigID` → `C_Traits.GetConfigInfo/GetTreeNodes/GetNodeInfo/GetEntryInfo/GetDefinitionInfo`.
  - Classic: `GetNumTalentTabs/GetTalentInfo`.

  Every call is wrapped in `pcall`, because the author was not sure which API the Forever client exposes. It also dumps the spellbook via `C_SpellBook`. — [SpellDump/Core.lua](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/SpellDump/Core.lua)
- **Gear reading and stat weights:**
  - `KingsGambit/src/client/RealLoot.lua` reads item info via `C_Item.GetItemInfo` and base stats via `C_Item.GetItemStats`. It maps `ITEM_MOD_*_SHORT` keys to short stat names and parses equip-effect lines from `C_TooltipInfo.GetHyperlink` with English patterns (spell power, hit, crit, mp5, AP, defense, dodge, parry, block).
  - `KingsGambit/src/loot/ItemFit.lua` holds per-spec stat weights for all 27 Vanilla specs and scores item fit.

  The author calls the weights "rough values … Suggestions, not truth", and they are Vanilla-style (no Haste/Expertise). — [RealLoot.lua](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/KingsGambit/src/client/RealLoot.lua), [ItemFit.lua](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/KingsGambit/src/loot/ItemFit.lua)
- `macros/TODO.md` says that from "the in-game dump of a level 32 warrior", Forever has new warrior talents (Spearing Strike, Bloodthrill, Weaponmaster, …) and new baseline abilities (Victory Rush, Tactical Mastery). — [macros/TODO.md](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/macros/TODO.md)
- King's Gambit is not beginner material. Its TOC loads about 70 Lua files, and it has a 280 KB design journal. It is valuable as an example of testable architecture (a mock client, tests run outside WoW, CI), but it is heavy reading. — [KingsGambit.toc](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/src/KingsGambit/src/KingsGambit.toc), [git tree](https://api.github.com/repos/Atraeau/WoW-Addons/git/trees/HEAD?recursive=1)
- Editor setup recommends the `sumneko.lua`, `ketho.wow-api` and `septh.wow-bundle` VS Code extensions. It points Lua LS at `types/` plus Ketho's Core annotations (`ketho.wow-api-0.22.3`), with the runtime set to Lua 5.1. — [.vscode/extensions.json](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/.vscode/extensions.json), [.vscode/settings.json](https://raw.githubusercontent.com/Atraeau/WoW-Addons/main/.vscode/settings.json)

**Safety**
- No executables or binaries in the tree apart from small `.tga` fixtures and docs. A grep for `loadstring`/`RunScript` in the Lua files I downloaded (SpellDump, WowApiExport, RealClient, ItemFit) returned zero hits. The code is plain, readable Lua, PowerShell and bash. The largest files are generated docs/types (`docs/api.json` at 2.6 MB, `types/WowForeverAPI.lua` at 990 KB) and the simulator HTML, which inlines fengari (943 KB). — [git tree](https://api.github.com/repos/Atraeau/WoW-Addons/git/trees/HEAD?recursive=1)
- Deploy scripts create junctions or symlinks from the game's AddOns folder into the repo's build output (no admin needed). The PowerShell scripts should be read before running, as with any script. — [README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)

### Inferences
- **Verdict: valid and useful, for learning and as reference tooling.** This is one of the few public resources built specifically for Forever's odd combination: a modern 12.x engine with Secret Values, a Classic project ID, Interface 16001 and the Camelot suffix. Its Forever API reference and LSP type file are the most directly valuable parts for a beginner. They tell you which functions actually exist on this client.
- It is a personal workspace, not a template product. A beginner should copy only the pattern of HelloForever (TOC plus Core.lua, which is trivial and generic) and write their own code, rather than forking the repo wholesale. Without a license, reusing nontrivial code such as `RealLoot.lua`'s stat parsing in a published addon needs the owner's permission. Opening an issue asking them to add a license (MIT, say) is the simplest fix.
- The ItemFit weights are Vanilla-era guesses and omit Forever's new stats (GearGuide's README says Forever adds Haste, Expertise and unified hit/crit; see B). Don't use them as the user's ranking source.
- The workspace is Windows-first (PowerShell scaffold and generators). The user is on macOS, so `deploy.sh` works but `new-addon.ps1` and the doc generators need PowerShell 7 (`pwsh`) or manual steps.
- Overall maintenance looks healthy (about 380 commits in two months, CI, tests), but it is a single maintainer with 17 stars, so there is a bus-factor risk.

### Gaps
- I did not verify in game which talent API (C_Traits vs classic `GetTalentTabInfo`) returns data on Forever. SpellDump tries both. GearGuide (see B) calls `GetTalentTabInfo`, which suggests the classic tab API works, but I did not confirm this.
- I did not read every Lua file. The safety scan covered the tree listing plus a sample of files, not a full audit of KingsGambit's roughly 70 files.
- The repo is only two months old, so I can't tell whether it will be maintained long term.

## (B) Best real, maintained templates and examples to start from

### Takeaway
For a beginner, combine four things:
1. The warcraft.wiki.gg "Create a WoW AddOn in 15 Minutes" tutorial, for fundamentals.
2. The wiki's "TOC format" page, for Forever's 16001 and `_Forever`/`_Camelot` specifics.
3. BigWigsMods/packager, which explicitly supports `forever`/`camelot`, for packaging.
4. Ketho's VS Code WoW API extension (plus Atraeau's Forever type file) for autocomplete.

The closest open-source examples to the user's goal (gear plus talents scored against stat weights) that already target Forever are **Azumazu/GearGuide-Forever** (GPL-3.0) and **turlockmike/pawn-forever** (MIT, a Pawn plugin). Both are brand new, single-author and low-star. Older Classic BiS addons (LoonBestInSlot, BiS Tooltip forks) target other clients and are mostly unlicensed.

### Cited Findings

**Official/community tutorials**
- warcraft.wiki.gg "Create a WoW AddOn in 15 Minutes" covers a HelloWorld folder with `.toc` and `.lua`, events via a frame, slash commands, SavedVariables, an options panel and namespaces. It recommends BugSack or `/console scriptErrors 1`, `/reload`, `/fstack`, `/dump`, `/etrace`, and Sumneko's Lua extension for VS Code. Its TOC example uses `## Interface: 120105` (Retail), and it does not mention Forever or Camelot. — [Create a WoW AddOn in 15 Minutes](https://warcraft.wiki.gg/wiki/Create_a_WoW_AddOn_in_15_Minutes)
- warcraft.wiki.gg "TOC format" is the authoritative Forever reference:
  - Forever's interface is 16001.
  - TOC suffixes are `_Forever` and `_Camelot`.
  - Multi-client interface lists look like `## Interface: <retail>, <forever>, <classic>, <classic_era>`.
  - Inline directives use `[AllowLoadGameType camelot]`.
  - `AddonCompartmentFunc` and `Bootstrap` are "supported in: Midnight and Forever".

  — [TOC format](https://warcraft.wiki.gg/wiki/TOC_format)
- Secret Values rules (no arithmetic, comparison or boolean tests on secret values in addon code; `issecretvalue`; Curves/ColorCurves for display) are documented on warcraft.wiki.gg. — [Patch 12.0.0/API changes](https://warcraft.wiki.gg/wiki/Patch_12.0.0/API_changes), [Secret aspects](https://warcraft.wiki.gg/wiki/Secret_aspects)

**Packaging/build templates**
- BigWigsMods/packager (195 stars, pushed 2026-11-05) is the standard CurseForge/Wago/WoWInterface release script. Its README shows `## Interface: 11509, 20506, 30405, 38002, 40402, 50504, 120100, 16001` "compatible with the latest version of all client flavors and Forever Beta", and a `ForeverOnly.lua [AllowLoadGameType camelot]` example. In `release.sh`, `16???` maps to `game_type="forever"`, `camelot` is an alias for `forever`, and `_Camelot.toc` is recognized. The GitHub API reports no SPDX license for the repo. — [packager README](https://github.com/BigWigsMods/packager/blob/master/README.md), [release.sh](https://github.com/BigWigsMods/packager/blob/master/release.sh), [GitHub API](https://api.github.com/repos/BigWigsMods/packager)
- Generic templates on GitHub:
  - kapresoft/wow-addon-template: MIT, 16 stars, last push 2024-05-15.
  - GoldpawsStuff/AddonTemplate: 6 stars, last push 2022-10-30.
  - layday/wow-addon-template: MIT, last push 2020-11-23.
  - tshallenberger/wow-addon-template: Ace3 plus a PowerShell build, last push 2022-01-09.

  None mention Forever. All are stale relative to the 12.x/Forever API. — [GitHub search: wow addon template](https://github.com/search?q=wow+addon+template&type=repositories), [kapresoft/wow-addon-template](https://github.com/kapresoft/wow-addon-template)
- DennysOliveira/wow-addon-dev (MIT, 19 stars, 2026-04) and TheMizeGuy/wow-addon-dev (MIT, 2026-07) are AI-agent "skills" for addon development covering Midnight 12.0+ Secret Values and API migration. They are not addon templates as such. — [DennysOliveira/wow-addon-dev](https://github.com/DennysOliveira/wow-addon-dev), [TheMizeGuy/wow-addon-dev](https://github.com/TheMizeGuy/wow-addon-dev)

**Developer tooling**
- Ketho/vscode-wow-api: MIT, 238 stars, last push 2026-10-03, latest release 0.22.3 on 2026-02-24. A code search of the repo found "forever" only in `src/data/cvar.ts`, and the README doesn't mention Forever. It provides Retail (modern) API annotations. — [Ketho/vscode-wow-api](https://github.com/Ketho/vscode-wow-api), [releases](https://github.com/Ketho/vscode-wow-api/releases)
- Gethe/wow-ui-source (1,102 stars, pushed 2026-11-20) mirrors Blizzard's UI source, and Ketho/BlizzardInterfaceResources (217 stars, pushed 2026-11-14) holds API and global dumps. Both are standard references for reading how Blizzard's own UI calls the API. — [Gethe/wow-ui-source](https://github.com/Gethe/wow-ui-source), [Ketho/BlizzardInterfaceResources](https://github.com/Ketho/BlizzardInterfaceResources)
- Atraeau's `types/WowForeverAPI.lua` and https://atraeau.github.io/WoW-Addons/ are generated from the Forever client's own `/api` docs, so they are the client-accurate complement to Ketho's Retail annotations. — [Atraeau README](https://github.com/Atraeau/WoW-Addons/blob/main/README.md)

**Open-source addons close to the user's goal (gear, talents and stat weights)**
- **Azumazu/GearGuide-Forever** (GPL-3.0, created 2026-11-18, pushed 2026-11-23, 0 stars):
  - It is a "gear planner addon for World of Warcraft: Forever". It recommends gear by class and level, shows sources, tracks acquired items and includes a gear browser.
  - It picks your spec "automatically from your talents".
  - "Each of the 28 specs has researched weights in `GearGuideTools/spec_weights/<CLASS>.json` … cross-checked from WoW: Forever guides (Icy Veins, wow.gg, Warcraft Tavern, Mobalytics) in November 2026, most marked preliminary … Forever's new stats are included: Haste, Expertise, and unified hit/crit."
  - TOC `## Interface: 16001`, `## X-License: GPL-3.0-or-later`.
  - `Scoring.lua` is a 21-line weighted-sum function that still contains a `TODO(human)` for armor-type and weapon adjustments.
  - `Core.lua` reads talent points via `GetTalentTabInfo`.

  — [GearGuide-Forever](https://github.com/Azumazu/GearGuide-Forever), [GearGuide.toc](https://github.com/Azumazu/GearGuide-Forever/blob/main/GearGuide/GearGuide.toc), [Scoring.lua](https://github.com/Azumazu/GearGuide-Forever/blob/main/GearGuide/Scoring.lua)
- **turlockmike/pawn-forever / CurseForge "Pawn Forever"** (MIT, created 2026-11-08, pushed 2026-11-22):
  - It is a plugin for Pawn (requires Pawn 2.14.2+). It reads Forever tooltip lines that Pawn misses (mana per 5, zone bonuses, block value, ranged AP, crit, and others) and adds Forever stat weights for every spec. It switches from leveling to endgame weights at 60, and credits GearQuest Forever for most weight tables.
  - TOC `## Interface: 16001`, `## Dependencies: Pawn`.
  - The CurseForge page shows about 336 downloads.

  — [GitHub API: pawn-forever](https://api.github.com/repos/turlockmike/pawn-forever), [Pawn_Forever.toc](https://github.com/turlockmike/pawn-forever/blob/main/Pawn_Forever/Pawn_Forever.toc), [CurseForge Pawn Forever](https://www.curseforge.com/wow/addons/pawn-forever)
- Pawn (by Vger) itself is maintained for Retail, Classic Era and MoP Classic. I found no Forever-specific Pawn release or statement from its author; Pawn Forever exists to fill that gap. — [CurseForge Pawn](https://www.curseforge.com/wow/addons/pawn), [CurseForge Pawn Forever](https://www.curseforge.com/wow/addons/pawn-forever)
- lgallucci/LoonBestInSlot (4 stars, pushed 2026-11-18, no license) has a TOC with `## Interface: 50504` (Mists Classic) and X-Min-Interface lines for Classic, BCC, Wrath and Cata. There is no 16001 entry, so it does not declare Forever support. — [LoonBestInSlot.toc](https://github.com/lgallucci/LoonBestInSlot/blob/main/LoonBestInSlot/LoonBestInSlot.toc)
- BiS Tooltip family on GitHub (JoVoCop/SOD_BISListTooltip MIT 2024; Tomzopo/BiS-Tooltip-SoD MIT 2024; DieQuelle/BisTooltipCA, an Anniversary fork from 2026-01 with no license) targets Season of Discovery or Anniversary, not Forever. — [GitHub search: bis tooltip classic](https://github.com/search?q=bis+tooltip+classic&type=repositories)
- Lethay/TalentedClassic (talent template UI, no license, last push 2024-09-28) is a Classic talent UI replacement. It is old, and I didn't check whether it supports Forever. — [Lethay/TalentedClassic](https://github.com/Lethay/TalentedClassic)
- The Forever addon ecosystem on GitHub is large and very new. A repository search for "wow-forever" returned about 4,200 repos and the topic `wow-forever` about 690, most created in the last few days with 0 stars. Relevant examples include fedeya/wisp-ai (GPL-3.0, 8 stars), "AI assistant for World of Warcraft: Forever. Ask about your quests, gear, talents and bags", and Cludes/cludesui, a UI suite for Retail and Forever. — [GitHub search: wow-forever](https://github.com/search?q=wow-forever&type=repositories), [topic: wow-forever](https://github.com/topics/wow-forever)
- A third-party site says Forever runs on the Midnight Retail client with interface 16001, so Retail addons that list 16001 load on Forever. This is consistent with the wiki, but it is a secondary source. — [kami-labs.fr: best WoW Forever addons](https://kami-labs.fr/en/addons-wow-forever/)

### Inferences
- **Recommended starting stack for the user (macOS):**
  1. Follow the wiki's 15-minute tutorial, but write the TOC as `## Interface: 16001` and/or name it `MyAddon_Forever.toc` (or `_Camelot.toc`).
  2. Install VS Code with sumneko Lua and Ketho WoW API, and add Atraeau's `types/WowForeverAPI.lua` to `Lua.workspace.library` (reading and using it locally as a type file is low-risk, but don't redistribute it without permission).
  3. Install BugSack and BugGrabber.
  4. Use `/reload`, `/fstack`, `/dump`, `/etrace`.
  5. Package later with BigWigsMods/packager via a `.pkgmeta` and GitHub Actions.
- For the gear-vs-ranking feature, study **GearGuide-Forever** (architecture, Forever-specific stat weights in JSON with sources) and **pawn-forever** (Forever tooltip parsing quirks). Note that GearGuide is GPL-3.0: copying its code makes your addon GPL. pawn-forever is MIT, which is the most permissive to borrow from. Alternatively, have your addon export data and let Pawn plus Pawn Forever handle scoring.
- Treat Classic-era BiS addons (LoonBestInSlot, BiS Tooltip) as data or UX inspiration only. Their item lists and stat models are for other clients, and most have no license.
- Because Forever uses the modern engine, Retail API docs and Ketho's annotations apply to most of the API surface. Gaps are Forever-specific removals and additions, which only a client-generated reference (Atraeau's) or in-game probing (`/dump`, BTPCompatCheck-style checks) catches.

### Gaps
- Several items in the brief were not checked individually: Ace3 template repos aimed at Forever (none found), AtlasLoot, ClassicItemLevel, RatingBuster, Wowhead talent-calculator export addons, and DevTool/BugSack Forever compatibility. My search for "talent export wowhead classic" on GitHub returned zero results.
- I didn't verify whether Ketho's vscode-wow-api will add a Forever flavor. Its last release (Feb 2026) predates the Forever launch window covered here.
- The Wowhead Forever pages (wowhead.com/forever) returned only client-download pages in search. I found no Wowhead developer guide for Forever addons.
- The quality and correctness of the GearGuide and Pawn Forever stat weights was not evaluated. GearGuide itself labels most weights "preliminary".
