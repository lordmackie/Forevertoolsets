# WoW Forever Toolset

The damage, threat and healing model behind the Build Calculator, the DPS Charts, the Gear Finder's stat weights and weapon picks, and the in-game addon.

## Language

### What is evaluated

**Spec**:
One of the 28 named builds of a class (for example `arms-warrior`), identified by its key, with its own **Rotation**.
_Avoid_: build key, talent spec (when you mean the key)

**Rotation**:
The abilities a **Spec** plays in a fight, which is what the model computes a **Result** for.
_Avoid_: priority, sim

**Rotation choice**:
How the model picks the **Rotation** for a request. With *own rotation*, a named **Spec** plays its own **Rotation** (the DPS Charts let a Survival Hunter switch to its ranged one where it does more; the Gear Finder's tools keep it melee). With *best rotation*, only a class is named, every **Rotation** the class has is tried, and the best one is kept for each **Result**.
_Avoid_: selection policy, pool

**Gear profile**:
The model's view of gear: summed stats plus main-hand, off-hand, ranged, wand and shield.
_Avoid_: gear set, loadout (when you mean the model input)

### How it is measured

**Fight mode**:
Who the character fights. *Elite* (the calculator): one elite of your level for single target, four for AoE. *Chart* (the DPS Charts): a raid boss three levels above you for single target.
_Avoid_: MODE (in prose), scenario

**Result**:
One number the model reports for a **Rotation**: single target, burst AoE, sustained AoE, threat, or healing.
_Avoid_: output, score
