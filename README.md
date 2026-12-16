# WoW Forever Toolset

Three tools for planning a character in **WoW Forever**, in one website: **[forevertoolsets.vercel.app](https://forevertoolsets.vercel.app)**

| Tool | What it answers |
|---|---|
| **Gear Finder** | What is the best gear for my class, spec and level, and where do I get it? |
| **Build Calculator** | How much damage, threat or healing does *my* build do, with *my* talents and gear? |
| **DPS Charts** | How do all 28 specs compare at level 60? |

Everything runs in your browser. There is nothing to install and no account to make.

---

## Using the site

- Switch tools with the tabs at the top. Each tool loads the first time you open its tab, then stays open, so your choices are still there when you come back.
- The Build Calculator loads a small Python engine the first time you open it. This takes a few seconds. "Calculator ready" appears when it's done.
- You can link straight to a tool by adding its name to the address:
  - [forevertoolsets.vercel.app/#gear-finder](https://forevertoolsets.vercel.app/#gear-finder)
  - [forevertoolsets.vercel.app/#build-calculator](https://forevertoolsets.vercel.app/#build-calculator)
  - [forevertoolsets.vercel.app/#dps-charts](https://forevertoolsets.vercel.app/#dps-charts)
- If you open the site without one of these, it shows the tool you used last, or the Gear Finder on your first visit.
- The site works on phones. On narrow screens the site name is hidden so all three tabs fit.

---

## Gear Finder

Shows the **top 3 items for every slot at your exact level**, and how to get each one. It ranks every piece of gear in Wowhead's WoW Forever database.

### How to use it

1. Pick your **Class** and **Specialization**.
2. Set your **Level**, with the slider or by typing it in.
3. Pick your **Faction** to hide the other faction's items, or leave it on *Both*.
4. Read down the table. Each slot shows picks #1 to #3 with their stats and a source box: the quest, the dropping mob and dungeon, the vendor, the crafting profession and skill, or "World drop".
5. Optionally, tick **Include items with no known source** to also see the roughly 1,400 items Wowhead has no source for. Some of these may never have been obtainable.
6. Healers only: tick **Healers: keep my best armor type** if you want plate (or mail) even where lighter armor heals more.

### How it ranks items

- **Only gear you can use.** It drops items whose required level is above yours, armor or weapons your class can't use, other classes' items, and the other faction's items when you pick one. Protection Warriors and Paladins skip two-handers because they need a shield.
- **Your best armor type.**
  - Warriors and Paladins wear plate from 40 and mail before that.
  - Hunters and Shamans wear mail from 40 and leather before that.
  - Rogues and Druids wear leather.
  - Mages, Priests and Warlocks wear cloth.
  - A slot only drops to the next armor type when nothing better is usable yet.
  - **Healers are the exception.** They wear whatever heals best among the armor their class can use, even if that puts a Paladin in cloth. Tick **Healers: keep my best armor type** to hold them to their best type instead.
- **A score for each item.** Each stat on the item is multiplied by your spec's weight for that stat, and the results are added up.
  - The weights come from the Build Calculator's own model, on each spec wearing the finder's own picks at levels 10, 20, 30, 40, 50 and 60.
  - **Damage specs:** how much each stat raises damage per second against an elite of your level, with mana running out as it would. Enhancement Shamans count as if they never run out of mana, since they drink between pulls.
  - **Healers:** mostly the most healing you can put out, plus getting through one pull before you drink.
  - **Tanks:** how long you survive plus threat.
  - Everyone also gets a small share for surviving while leveling.
  - Hit and expertise have a cap: past it, more does nothing against an elite of your level. They get one weight below the cap and one above it (often 0). An item's hit counts at the weight below the cap only as far as the finder's other picks leave room.
- **Weapons picked by simulation** for specs that swing a weapon: Warriors, Rogues, Retribution and Protection Paladins, Enhancement Shamans, Feral Druids and Survival Hunters.
  - Speed and weapon type matter too much for a stat score to judge them.
  - So the #1 weapon is the one that does the most damage (or threat, for tanks) in the Build Calculator's model.
  - A new weapon only takes over the #1 spot when it does more than 0.5% better, so near-ties don't flip back and forth.
  - When you dual-wield, the #1 and #2 weapons are the pair it picked.
- **Weapon setups:**
  - Fury Warriors and Rogues dual-wield, so you wear the #1 and #2 one-handers together.
  - Arms Warriors, Retribution Paladins, Enhancement Shamans and Feral Druids use a two-hander.
  - Every other spec gets whichever scores higher: a two-hander, or a one-hander plus an off-hand.
- **Rings and trinkets come in pairs.** You wear the #1 and #2 together.
  - Some rings and trinkets are Unique-Equipped in a group: you can wear only one of them (for example Rune of Duty and Rune of Perfection, or the Bronze Dragonflight signets).
  - So #2 is always the best item you can wear alongside #1. An item from #1's group can still show at #3, as a swap for #1, marked "Can't be worn with #1".

### Things it can't judge

- Equip and use effects (common on trinkets), set bonuses and resistances aren't scored. Treat the trinket picks as a shortlist.
- Close scores are effectively ties.

---

## Build Calculator

Builds a character the way you would in game and works out what it does: **DPS for every build, plus threat (TPS) for tanks and healing (HPS) for healers.**

### How to use it

1. Pick a **class**, then a **role**: DPS, Tank or Healer. Tank and Healer are only offered to classes that can fill them.
2. **Spend talents.** Left-click a talent to add a rank and right-click to remove one. Your level is 9 plus the points you spend, up to 51 points (level 60). *Reset talents* clears them.
3. **Fill your gear.** Click a slot to choose an item.
   - The item list can be filtered to *only my level and below* and *only items with a known source*.
   - Empty slots count as empty.
4. Press **Calculate**.

### What you get

- **Single-target DPS:** one elite of your level, in a 2-minute fight.
- **Burst AoE DPS:** total damage to four elites of your level in a 30-second pull, starting with full mana, as if you drank before it.
- **Sustained AoE DPS:** the same pull repeated without drinking. One mana bar plus regeneration has to last 2 minutes of pulls (and a Warlock's Life Tap health likewise). Mana-hungry casters drop the most here.
- **The rotation behind each number.** Select any of the result boxes (single-target, burst AoE, sustained AoE, and the threat boxes for tanks) to see the rotation used for that number, with a bar for each ability's damage or threat.
- **Tanks:** single-target and AoE threat per second. The rotation is played for threat, and the DPS shown is that rotation's damage. Paladin tanks use Seal of Fury once they learn it. Warrior and Bear tanks gain Rage from the hits they take, as Forever does it: your armor doesn't matter, but misses, dodges and parries give none, so more avoidance means a little less Rage. A Warrior's Revenge needs a block, dodge or parry first, and Shield Block can buy the missing ones.
- **Healers:** healing per second, casting non-stop on one target, and how long until they run out of mana.
  - A Holy Paladin with Infusion of Light casts Holy Shock on cooldown when that heals more. Its crits make Holy Light up to 1 second faster for 15 seconds, so the result counts the share of the fight that is up.
  - A Priest's Power Word: Shield adds up its bonuses (Improved Power Word: Shield, Twin Disciplines, Power Infusion). Spiritual Healing raises the amount healed, so it doesn't raise the Shield. Penance's healing adds up Spiritual Healing and Twin Disciplines the same way.
  - A Restoration Shaman's Riptide is one heal over time on one target: six ticks per 15 seconds, and casting it again early adds only one more tick. Chain Heal gets Riptide's bonus only in a rotation that keeps Riptide up. Mana Tide Totem gives the mana of the rank you have at your level.
  - Mental Agility makes a Priest's Smite, Holy Fire and instant spells 3 / 7 / 10% cheaper, as its tooltip says, and combines with Shadowform's half cost by multiplying. Shadow Word: Death gets no discount: the game files leave it out.
- **Your character sheet:** your unbuffed stats, like the in-game sheet with buffs off, next to the stats the model actually uses (your own buffs, forms, target debuffs and fight averages).

### How it decides

- **The rotation is chosen for you.** It tries every rotation your class has. Single target, burst AoE and sustained AoE each keep their own best rotation (tanks: the most threat).
  - A Cat Form Druid may shift out to Hurricane a pack. Shifting out is free, but each pull is charged one Cat Form shift back (55% of base mana, less with Natural Shapeshifter).
  - A Balance Druid fills with Starfire, Wrath, or (with Eclipse) one Wrath and two faster Starfires, whichever does the most damage. Eclipse also adds Wrath crit at all times, and Moonkin Form adds 10% Arcane and Nature damage.
  - A Survival Hunter may step back to range for AoE (Multi-Shot, Volley, Explosive Trap). Volley has a 30-second cooldown, so the spare global cooldowns go to Arcane Shot and Serpent Sting on the main target.
  - A Rogue with an off hand puts Instant Poison on both weapons, or from level 30 Deadly Poison on the off hand, whichever does more. Deadly Poison stacks up to 5 times and falls off after 12 seconds without a new one.
  - Debuffs the spec applies itself (Sunder Armor, Expose Armor, Faerie Fire, Curse of the Elements) are only used when they add damage.
- **Only what your build knows is used.**
  - Every spell is used at the highest rank available at your level.
  - Abilities that come from a talent are only used if you took that talent.
  - Stances, forms, pets, poisons, totems and mana tools appear at the level you learn them: for example Bear Form at 10, Cat Form at 20, Berserker Stance at 30, and the Succubus at 20.
- **Downranking.** When mana runs short, casters may mix in a lower rank of their main spell. Under WoW Forever's rule, a rank keeps its full spell power bonus for 17 levels after you learn it, then loses 5% per level.
- **Frost Nova into Shatter.** Mages can freeze the elite with Frost Nova and follow with a shattered Ice Lance or Frostbolt. The calculator only does this when it adds damage within your mana. Raid bosses can't be frozen, so the DPS Charts never use it.

### Build code (debugging)

The **Build code** panel at the bottom turns your whole build into a code you can copy: class, role, talents and gear. Paste a code back in to load that exact build. It's there so a build can be shared when tracking down a bug.

---

## DPS Charts

Compares **all 28 WoW Forever specs at level 60**. Each spec uses a 51-point build for its role and the Gear Finder's best-in-slot gear.

### The charts

- **DPS tab**
  - **Single-target DPS:** against a level-63 raid boss, in a 2-minute fight.
  - **Burst AoE DPS:** total damage to four level-60 elites in a 30-second pull, starting with full mana.
  - **Sustained AoE DPS:** the same pull, pull after pull, with one mana bar lasting 2 minutes of pulls.
  - AoE uses the same rotation style as the spec's single target, except Survival Hunters, who switch to ranged AoE because it beats their melee AoE.
- **TPS tab:** single-target and AoE threat for the four specs that can tank.
- **HPS tab:** healing per second and time until out of mana for the five healing specs.

The **"How these numbers were made"** section at the bottom of the page lists every assumption: enemy armor and hit tables, how crits, mana, Rage, pets and totems work, and each class's special cases.

### Why the Build Calculator and the DPS Charts differ at level 60

They use the same models. The charts fight a **level-63 raid boss** for single target, while the calculator fights an **elite of your own level**. That makes the calculator's level-60 single-target numbers higher than the charts'.

---

## Ground rules all three tools share

- **WoW Forever's numbers come first.** Blizzard's official patch notes win whenever they give a number. Everything else about spells, talents and items comes from Wowhead's live WoW Forever data. Where Forever publishes no number, Classic's formulas, coefficients and hit tables are used.
- **Self-buffs and the spec's own debuffs only.** No raid buffs or other players' debuffs, and no consumables. The numbers describe playing on your own or in a normal group, not a raid ranking.
- **Everything is limited:** mana, Rage, Energy, health and cooldowns.
- **Health:** your class's base health at your level, plus health from Stamina. Forever doesn't publish base health, so Classic's values are used. A level-22 Druid checked in game matches them.
- **Talent damage bonuses are added together**, not multiplied, unless a talent says otherwise.
- **Pets:** Hunters use a Cat. Warlocks use the Succubus, or the Imp before level 20.
- **Survival Hunters** play melee in single target, unless their ranged rotation does more damage.

---

## Data and credits

- Item, spell and talent data, and the item and talent icons: [Wowhead – WoW Forever](https://www.wowhead.com/forever/items). Items were pulled on Nov 19, 2026. Their stats were checked against Wowhead's live item tooltips on Nov 25, which added the stats of the crafted Tier 1 sets.
- Rage and Feral scaling values: the [wowsims WoW Forever simulator](https://github.com/wowsims/forever). Rage from hits taken: Blizzard's October 8 beta note gives the rule's range and wowsims the values, checked in game with a level-16 Bear.
- Profession skill levels, where Wowhead lacks them: wowtbc.gg's profession guides.
- The Gear Finder's stat-weight simulation code is linked from its "How the ranking works" section.

This is a fan-made project. It is not affiliated with Blizzard Entertainment.

---

## Repository layout

The website is the `site` folder. This README is kept at the top of the repository and is not part of the site.

```
site/
  index.html     the Toolset page: tab strip and one frame per tool
  gear/          Gear Finder: page, item data, simulation code
  calc/          Build Calculator: page, item and talent data, icons,
    py/          the calculation model (Python, served as .txt)
    pyo/         the Python runtime (Pyodide) that runs it in the browser
  charts/        DPS Charts
```

The site is static, with no build step. Vercel serves the `site` folder as it is.

The `tools` folder holds offline checks only. One of them, the page snapshot, opens the pages in a headless browser (Playwright, installed only for the checks with `cd tools && npm ci && npx playwright install chromium`). Nothing from `tools` is part of the site.

## How updates are made

1. Every change starts as a ticket. Scripted checks run the model's test cases, rebuild the generated data, and open every page before and after the change, comparing each view's text and pixels.
2. Agent reviewers read the change. It then goes to GitHub as a pull request, where the same checks run again on a clean machine.
3. When the owner merges the pull request, Vercel publishes the site.
