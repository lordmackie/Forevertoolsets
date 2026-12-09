# WoW Forever Toolset

The damage, threat and healing model behind the Build Calculator, the DPS Charts, the Gear Finder's stat weights and weapon picks, and the in-game addon.

## Language

### What is evaluated

**Spec**:
One of the 28 named builds of a class (for example `arms-warrior`), identified by its key, with its own **Rotation**.
_Avoid_: build key, talent spec (when you mean the key)

**Gear Finder role**:
What a **Spec**'s gear is ranked for: `melee`, `ranged`, `caster`, `tank` or `heal` (`tools/data/classes.json`, and `data.json`'s specs). Not the model's role (`dps`, `tank`, `healer`), which says which **Results** a request is for.
_Avoid_: role (alone, when both could be meant), archetype

**Rotation**:
The abilities a **Spec** plays in a fight, which is what the model computes a **Result** for.
_Avoid_: priority, sim

**Rotation choice**:
How the model picks the **Rotation** for a request. With *own rotation*, a named **Spec** plays its own **Rotation** (the DPS Charts let a Survival Hunter switch to its ranged one where it does more; the Gear Finder's tools keep it melee). With *best rotation*, only a class is named, every **Rotation** the class has is tried, and the best one is kept for each **Result**.
_Avoid_: selection policy, pool

**Gear profile**:
The model's view of gear: summed stats plus main-hand, off-hand, ranged, wand and shield.
_Avoid_: gear set, loadout (when you mean the model input)

**Gear entry**:
One worn item as the model's input, `{slot, equip, type, stats, speed}`; a list of them becomes the **Gear profile**. Python builds one from an **Item row** with `items.gear_entry`.
_Avoid_: gear item, payload item

### Items

**Item row**:
One item as stored on disk: a compact array whose fields are read by name, in one of two **Layouts**.
_Avoid_: item tuple, record (when you mean the stored array)

**Layout**:
The order of an **Item row**'s fields. *Gear* is the Gear Finder's `data.json` items; *calc* is the Build Calculator's `items.json`. Both are listed in `tools/data/item_fields.json`.
_Avoid_: schema, format

**Equip**:
The slot an item goes into as the game names it (`Head`, `One-Hand`, `Off Hand (Shield)`). Not the calculator's or the Gear Finder's own slot or row (`Finger 1`, `Rings`).
_Avoid_: slot (when you mean the item's own)

### How it is measured

**Fight mode**:
Who the character fights. *Elite* (the calculator): one elite of your level for single target, four for AoE. *Chart* (the DPS Charts): a raid boss three levels above you for single target.
_Avoid_: MODE (in prose), scenario

**Result**:
One number the model reports for a **Rotation**: single target, burst AoE, sustained AoE, threat, or healing.
_Avoid_: output, score

### What the character has

**Character sheet**:
The calculator's Stats block: each stat in two columns, **Unbuffed** and **Model stats** ("In the model"), from one stats step per class (`model.stats`, `engine.sheet`). The model column follows the selected model: the spec's own **Rotation**, or with *best rotation* the single-target one (DPS), the threat one (tank) or the healing one (healer).
_Avoid_: stats panel, char (the raw `M.char` stats)

**Unbuffed**:
Base stats, gear and passive talents only, like the in-game sheet with your buffs off. A talent is passive when it applies with no buff, form, stance, aura, weapon imbue or target debuff active.
_Avoid_: base stats (they exclude gear), naked

**Model stats**:
Exactly the stats a class's formula reads for its **Rotation**: **Unbuffed** plus its own buffs, forms, target debuffs and fight averages. A stat the formula does not read has none (the sheet shows "—").
_Avoid_: buffed stats, final stats (in prose; `final` is the code's layer name)

### How work is checked

**Expected changes**:
The part of a ticket, agreed with the owner at the end of grilling, that says what the work may move: hand-edited files (as globs), and which **Specs** (with an optional level range) may change in the golden tests, the DPS Charts and the Gear Finder. Anything it does not name must stay as it was. Written as a fenced `expected` block under `## Expected changes` (`docs/agents/issue-tracker.md`); `tools/ticket_check.py` reads it.
_Avoid_: scope, allowed diff

**Fast lane**:
A ticket that cannot change the site and skips the grilling: its **Expected changes** say `lane: fast`, leave golden, charts, gear and pages at `none`, and list only files outside `site/`, `addon/` and the guard rails (the files that decide how agents are checked). The agent writes its Decisions and may add such files to it later; the owner's check is the pull request. Rules in `docs/agents/issue-tracker.md`.
_Avoid_: quick ticket, small ticket

**Batch**:
Up to four grilled tickets on different **Specs** that rewrite the same generated files, implemented on one branch with one regen, one golden promote and one pull request. A small batch ticket lists them on a `Batch:` line; its **Expected changes** are the members' blocks combined by the tools, never written by hand. Rules in `docs/agents/issue-tracker.md`.
_Avoid_: bundle, combined ticket
