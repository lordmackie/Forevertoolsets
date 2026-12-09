"""51-point level-60 builds for every spec (role-first), mostly from the spec's own tree.

The DPS Charts' builds (tools/run_charts.py) and the weapon-pick search's talents (tools/gear_weapons.py, cut down
in tree order by level). Copied from the original builds.py on Nov 25, 2026; only the talents9.json path changed.
Run it to check every build is legal (51 points, tier and prerequisite rules) against data/talents9.json.
"""
import json, os, re, sys
B = {}
B['arms-warrior'] = ('warrior', {'Improved Heroic Strike': 3, 'Improved Rend': 3, 'Improved Charge': 2, 'Improved Tactical Mastery': 3,
    'Improved Overpower': 2, 'Anger Management': 1, 'Deep Wounds': 3, 'Spearing Strike': 1, 'Two-Handed Weapon Specialization': 3,
    'Impale': 2, 'Bloodthrill': 2, 'Sweeping Strikes': 1, 'Weaponmaster': 5, 'Improved Slam': 2, 'Mortal Strike': 1,
    'Cruelty': 5, 'Unbridled Wrath': 5, 'Booming Voice': 5, 'Lingering Rage': 2})
B['fury-warrior'] = ('warrior', {'Cruelty': 5, 'Booming Voice': 5, 'Unbridled Wrath': 5, 'Furious Precision': 3, 'Piercing Howl': 1,
    'Enrage': 1, 'Reckless Swings': 1, 'Dual Wield Specialization': 5, 'Death Wish': 1, 'Improved Berserker Rage': 2,
    'Improved Intercept': 1, 'Improved Whirlwind': 2, 'Flurry': 3, 'Bloodthirst': 1,
    'Improved Heroic Strike': 3, 'Improved Rend': 3, 'Improved Overpower': 2, 'Improved Tactical Mastery': 3, 'Anger Management': 1, 'Deep Wounds': 3})
B['protection-warrior'] = ('warrior', {'Shield Specialization': 5, 'Improved Bloodrage': 2, 'Anticipation': 5, 'Improved Revenge': 3,
    'Improved Thunder Clap': 3, 'Last Stand': 1, 'Master of Defense': 2, 'Defiance': 3, 'Improved Sunder Armor': 3, 'Vanguard': 1,
    'Improved Shield Bash': 2, 'Improved Shield Wall': 2, 'Concussion Blow': 1, 'Focused Rage': 3, 'Bastion': 5, 'Shield Slam': 1,
    'Deflection': 5, 'Improved Heroic Strike': 3, 'Cruelty': 1})
B['combat-rogue'] = ('rogue', {'Coup de Grace': 3, 'Efficient Strikes': 2, 'Precision': 3, 'Deflection': 3, 'Endurance': 2,
    'Riposte': 1, 'Composure': 2, 'Flawless Execution': 1, 'Weapon Expertise': 2, 'Aggression': 3, 'Dual Wield Specialization': 2,
    'Blade Flurry': 1, 'Hack and Slash': 5, 'Flash of Steel': 5, 'Adrenaline Rush': 1,
    'Malice': 5, 'Ruthlessness': 3, 'Improved Slice and Dice': 3, 'Lethality': 2, 'Vigor': 2})
B['assassination-rogue'] = ('rogue', {'Malice': 5, 'Ruthlessness': 3, 'Improved Slice and Dice': 3, 'Vigor': 2, 'Lethality': 2,
    'Vile Poisons': 5, 'Cold Blood': 1, 'Improved Poisons': 5, 'Relentless Strikes': 5, 'Venom': 1, 'Seal Fate': 3, 'Mutilate': 1,
    'Coup de Grace': 3, 'Lightning Reflexes': 2, 'Precision': 3, 'Puncturing Wounds': 3, 'Endurance': 2, 'Composure': 2})
B['subtlety-rogue'] = ('rogue', {'Opportunity': 5, 'Camouflage': 3, 'Dirty Tricks': 2, 'Serrated Blades': 3, 'Premeditation': 1,
    'Initiative': 2, 'Ghostly Strike': 1, 'Elusiveness': 2, 'Quick Getaway': 2, 'Hemorrhage': 1, 'Preparation': 1,
    'Heightened Senses': 2, 'Boot Knife': 5, 'Death Mark': 1,
    'Malice': 5, 'Ruthlessness': 3, 'Improved Slice and Dice': 3, 'Lethality': 2, 'Vigor': 2, 'Improved Poisons': 5})
B['beast-mastery-hunter'] = ('hunter', {'Deadly Aspects': 5, 'Focused Fire': 2, 'Improved Aspect of the Monkey': 3, 'Unleashed Fury': 5,
    'Bestial Swiftness': 1, 'Ferocity': 5, 'Summon Hawk': 1, 'Intimidation': 1, 'Spirit Bond': 1, 'Bestial Discipline': 2, 'Frenzy': 5, 'Bestial Wrath': 1,
    'Lethal Attacks': 5, 'Careful Aim': 5, 'Efficiency': 5, 'Improved Arcane Shot': 4})
B['marksmanship-hunter'] = ('hunter', {'Lethal Attacks': 5, 'Careful Aim': 5, 'Efficiency': 5, 'Improved Stings': 3,
    'Rapid Killing': 2, 'Improved Arcane Shot': 5, 'Trueshot Aura': 1, 'Mortal Shots': 5, 'Rapid Recuperation': 2,
    'Barrage': 3, 'Ranged Weapon Specialization': 5, 'Sniper Shot': 1, 'Improved Tracking': 5, 'Deadly Aspects': 4})
B['survival-hunter'] = ('hunter', {'Improved Tracking': 5, 'Savage Strikes': 2, 'Survivalist': 3, 'Surefooted': 3, 'Clever Traps': 2,
    "Predator's Edge": 5, 'Resourcefulness': 2, 'Expose Prey': 2, 'Strider Kick': 1, 'Lightning Reflexes': 5, 'Lacerating Strikes': 1,
    'Lethal Attacks': 5, 'Careful Aim': 5, 'Deadly Aspects': 5, 'Focused Fire': 2, 'Improved Aspect of the Monkey': 3})
B['fire-mage'] = ('mage', {'Incineration': 5, 'Accelerant': 5, 'Ignite': 5, 'Improved Fire Blast': 2, 'Pyroblast': 1,
    'Improved Flamestrike': 2, 'Improved Scorch': 3, 'Heating Up': 1, 'Master of Elements': 1, 'Critical Mass': 3, 'Blast Wave': 1,
    'Fire Power': 3, 'Combustion': 1, 'Precision': 3, 'Frost Warding': 2, 'Ice Shards': 5,
    'Wand Specialization': 2, 'Improved Channeling': 3, 'Arcane Concentration': 3})
B['frost-mage'] = ('mage', {'Improved Frostbolt': 5, 'Precision': 3, 'Ice Shards': 5, 'Permafrost': 2, 'Frost Channeling': 3,
    'Ice Lance': 1, 'Improved Blizzard': 1, 'Shatter': 3, 'Arctic Reach': 2, 'Fingers of Frost': 2, 'Improved Cone of Cold': 3,
    'Cold Snap': 1, "Winter's Chill": 5, 'Ice Barrier': 1,
    'Wand Specialization': 2, 'Improved Channeling': 3, 'Arcane Concentration': 5, 'Missile Barrage': 2, 'Arcane Subtlety': 2})
B['arcane-mage'] = ('mage', {'Improved Channeling': 5, 'Arcane Concentration': 5, 'Missile Barrage': 2, 'Arcane Subtlety': 2,
    'Arcane Impact': 3, 'Arcane Blast': 1, 'Arcane Geometry': 1, 'Arcane Wrath': 1, 'Arcane Meditation': 3, 'Improved Counterspell': 1,
    'Presence of Mind': 1, 'Arcane Mind': 5, 'Arcane Instability': 3, 'Arcane Power': 1, 'Arcane Resilience': 3,
    'Incineration': 5, 'Accelerant': 5, 'Precision': 3, 'Frost Warding': 1})
B['shadow-priest'] = ('priest', {'Shadow Focus': 5, 'Improved Mind Blast': 5, 'Improved Shadow Word: Pain': 2, 'Mind Flay': 1,
    'Improved Mind Flay': 2, 'Shadow Weaving': 3, 'Vampiric Embrace': 1, 'Dark Inspiration': 3, 'Silence': 1,
    'Devouring Contagion': 2, 'Darkness': 5, 'Early Demise': 2, 'Shadowform': 1,
    'Twin Disciplines': 5, 'Mental Strength': 5, 'Silent Resolve': 1, 'Inner Focus': 1, 'Mental Agility': 3, 'Meditation': 1,
    'Improved Inner Fire': 2})
B['holy-priest'] = ('priest', {'Holy Specialization': 5, 'Improved Renew': 3, 'Divine Fury': 5, 'Holy Nova': 1, 'Inspiration': 3,
    'Improved Healing': 3, 'Searing Light': 2, 'Spiritual Guidance': 5, 'Litany of Light': 2, 'Spirit of Redemption': 1,
    'Spiritual Healing': 3, 'Prayer of Mending': 1,
    'Twin Disciplines': 5, 'Mental Strength': 5, 'Meditation': 3, 'Inner Focus': 1, 'Improved Power Word: Shield': 3})
B['discipline-priest'] = ('priest', {'Twin Disciplines': 5, 'Mental Strength': 5, 'Martyrdom': 2, 'Meditation': 3, 'Inner Focus': 1,
    'Improved Power Word: Shield': 3, 'Mental Agility': 3, 'Soul Warding': 1, 'Improved Inner Fire': 3, 'Penance': 1,
    'Renewed Hope': 5, 'Divine Aegis': 3, 'Power Infusion': 1,
    'Holy Specialization': 5, 'Improved Renew': 3, 'Divine Fury': 5, 'Twilight Focus': 2})
B['elemental-shaman'] = ('shaman', {'Concussion': 5, 'Elemental Alacrity': 3, 'Call of Flame': 3, 'Reverberation': 4,
    'Elemental Focus': 1, 'Trial by Fire': 2, 'Eye of the Storm': 2, 'Call of Thunder': 1, 'Lightning Overload': 3,
    'Elemental Reach': 1, 'Elemental Fury': 5,
    'Thundering Strikes': 5, 'Ancestral Knowledge': 5, 'Improved Lightning Shield': 3, 'Guardian Totems': 2,
    'Shamanistic Focus': 1, 'Elemental Weapons': 3, 'Toughness': 1, 'Mental Quickness': 1})
B['enhancement-shaman'] = ('shaman', {'Thundering Strikes': 5, 'Ancestral Knowledge': 5, 'Mental Dexterity': 3, 'Guardian Totems': 2,
    'Elemental Weapons': 3, 'Shamanistic Focus': 1, 'Flurry': 5, 'Stormstrike': 1, 'Spirit Weapons': 1, 'Mental Quickness': 2,
    'Improved Stormstrike': 2, 'Maelstrom Weapon': 5, 'Rage of the Farseer': 1,
    'Concussion': 5, 'Reverberation': 5, 'Elemental Devastation': 3, 'Elemental Focus': 1, 'Convection': 1})
B['restoration-shaman'] = ('shaman', {'Improved Healing Wave': 5, 'Tidal Focus': 5, 'Mindfulness': 3, 'Totemic Focus': 2,
    'Ancestral Healing': 3, 'Healing Focus': 2, 'Water Shield': 1, 'Tidal Mastery': 5, 'Restorative Totems': 3, 'Mana Tide Totem': 1,
    'Healing Way': 3, "Nature's Swiftness": 1, 'Purification': 5, 'Riptide': 1,
    'Ancestral Knowledge': 5, 'Thundering Strikes': 5, 'Mental Dexterity': 1})
B['affliction-warlock'] = ('warlock', {'Suppression': 5, 'Improved Corruption': 5, 'Improved Drains': 3, 'Grim Reach': 2,
    'Improved Bane of Agony': 2, 'Pandemic': 3, 'Malevolence': 5, 'Nightfall': 2, 'Siphon Life': 1, 'Soul Siphon': 3,
    'Shadow Mastery': 5, 'Wrack': 1, 'Improved Shadow Bolt': 5, 'Bane': 5, 'Ruin': 4})
B['demonology-warlock'] = ('warlock', {'Unholy Power': 5, 'Fel Vitality': 3, 'Demonic Aegis': 2, 'Improved Sayaad': 3,
    'Demonic Sacrifice': 1, 'Master Summoner': 1, 'Decimation': 2, 'Demonic Brand': 3, 'Demonic Knowledge': 3, 'Soul Link': 1,
    'Improved Felhunter': 1, 'Master Demonologist': 5, 'Demonic Pact': 1,
    'Improved Shadow Bolt': 5, 'Bane': 5, 'Ruin': 5, 'Agonizing Flames': 3, 'Cataclysm': 2})
B['destruction-warlock'] = ('warlock', {'Improved Shadow Bolt': 5, 'Bane': 5, 'Aftermath': 5, 'Ruin': 5, 'Shadowburn': 1,
    'Agonizing Flames': 3, 'Conflagrate': 1, 'Intensity': 1, 'Fire and Brimstone': 3, 'Bane of Havoc': 1, 'Shadow and Flame': 5,
    'Incinerate': 1, 'Suppression': 5, 'Improved Corruption': 5, 'Improved Life Tap': 2, 'Grim Reach': 2, 'Soul Harvest': 1})
B['balance-druid'] = ('druid', {'Genesis': 5, 'Starlight Wrath': 5, 'Moonglow': 3, "Nature's Majesty": 2, "Nature's Reach": 2,
    'Moon and Stars': 2, "Nature's Splendor": 1, 'Improved Entangling Roots': 1, 'Insect Swarm': 1, 'Vengeance': 5,
    'Improved Starfire': 2, "Nature's Grace": 1, 'Eclipse': 3, 'Dreamstate': 1, 'Moonkin Form': 1,
    'Heart of the Wild': 5, 'Naturalist': 5, 'Reflection': 3, 'Natural Shapeshifter': 3})
B['feral-dps-druid'] = ('druid', {'Ferocity': 5, 'Feral Instinct': 3, 'Feral Swiftness': 2, 'Shredding Attacks': 3, 'Savage Fury': 2,
    'Sharpened Claws': 2, 'Feral Charge': 1, 'Predatory Strikes': 3, 'Predatory Discipline': 1, 'Blood Frenzy': 2,
    'Leader of the Pack': 1, 'Natural Instinct': 2, 'Rend and Tear': 5, 'Shifting Power': 1,
    'Genesis': 5, "Nature's Majesty": 2, 'Heart of the Wild': 5, 'Naturalist': 5, 'Natural Shapeshifter': 1})
B['feral-tank-druid'] = ('druid', {'Ferocity': 5, 'Thick Hide': 3, 'Feral Instinct': 2, 'Brutal Impact': 1, 'Sharpened Claws': 2,
    'Savage Fury': 2, 'Feral Charge': 1, 'Predatory Strikes': 3, 'Lacerate': 1, 'Blood Frenzy': 2, 'Leader of the Pack': 1,
    'Natural Instinct': 2, 'Natural Reaction': 5, 'Rend and Tear': 2, 'Primal Bite': 1,
    'Heart of the Wild': 5, 'Naturalist': 5, 'Natural Shapeshifter': 1, 'Genesis': 5, "Nature's Majesty": 2})
B['restoration-druid'] = ('druid', {'Heart of the Wild': 5, 'Naturalist': 5, 'Reflection': 3, 'Gift of Nature': 5, 'Bloom': 1,
    'Improved Rejuvenation': 3, 'Swiftmend': 1, 'Tranquil Spirit': 1, "Nature's Swiftness": 1, 'Living Spirit': 3,
    'Improved Regrowth': 5, 'Wild Growth': 1,
    'Genesis': 5, 'Moonglow': 3, "Nature's Majesty": 2, "Nature's Splendor": 1, "Nature's Reach": 2, 'Moon and Stars': 2, 'Starlight Wrath': 2})
RET31 = {'Benediction': 5, 'Conviction': 3, 'Improved Judgement': 2, 'Sanctified Judgement': 3, 'Seal of Command': 1,
         'Pursuit of Justice': 2, 'Sacred Arbiter': 1, 'Two-Handed Weapon Specialization': 3, 'Vengeance': 3, 'Repentance': 1,
         'Eye for an Eye': 1, 'Champion of the Light': 5, 'Unsealed Wrath': 1}
B['retribution-paladin'] = ('paladin', dict(RET31, **{'Divine Strength': 5, 'Improved Seals': 5, 'Reverence': 2, 'Holy Conduit': 2,
    'Purifying Power': 2, 'Divine Precision': 2, 'Divine Intellect': 2}))
PROT_CORE = {'Redoubt': 5, 'Precision': 3, 'Sacred Duty': 2, 'Shield Specialization': 2, 'Toughness': 5, "Templar's Bulwark": 1,
             'Swift Judgement': 1, 'Improved Righteous Fury': 3, 'Anticipation': 5, 'Holy Shield': 1, 'Reckoning': 5,
             'Iron Creed': 3, 'Shieldsworn': 1}
B['protection-paladin'] = ('paladin', dict(PROT_CORE, Deflection=5, Benediction=5, **{'Improved Judgement': 2, 'Conviction': 2}))
B['holy-paladin'] = ('paladin', {'Spiritual Focus': 5, 'Healing Light': 3, 'Reverence': 2, 'Divine Favor': 1, 'Illumination': 5,
    'Holy Conduit': 2, 'Divine Precision': 2, 'Infusion of Light': 2, 'Oath of Light': 1, 'Holy Shock': 1, 'Boundless Light': 2,
    'Consecrated Ground': 2, 'Holy Power': 5, "Light's Vigil": 1,
    'Divine Intellect': 5, 'Benediction': 5, 'Conviction': 3, 'Improved Judgement': 2, 'Sanctified Judgement': 2})

T = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'talents9.json'), encoding='utf-8'))

def check(key):
    cls, build = B[key]
    tal = {x['name']: x for x in T[cls]['talents']}
    errs = []
    if sum(build.values()) != 51: errs.append(f'total {sum(build.values())}')
    for n, r in build.items():
        if n not in tal: errs.append(f'unknown {n}'); continue
        x = tal[n]
        if r > x['max']: errs.append(f'{n} {r}>{x["max"]}')
        before = sum(rr for nn, rr in build.items() if nn in tal and tal[nn]['tree'] == x['tree'] and tal[nn]['row'] < x['row'])
        if before < 5 * x['row']: errs.append(f'{n}: tier {x["row"]} needs {5*x["row"]} in {x["tree"]}, has {before}')
        m = re.search(r'Requires \d+ points? in (.+?)(?:;|$)', (x.get('req') or '').split(';', 1)[1] if ';' in (x.get('req') or '') else '')
        for pre in re.findall(r'Requires (\d+) points? in ([^;]+?)(?=;|$)', x.get('req') or ''):
            pn = pre[1].strip()
            if pn.endswith('Talents'): continue
            if build.get(pn, 0) < tal.get(pn, {}).get('max', 1): errs.append(f'{n} needs {pn} maxed')
    trees = {}
    for n, r in build.items():
        if n in tal: trees[tal[n]['tree']] = trees.get(tal[n]['tree'], 0) + r
    return errs, trees

if __name__ == '__main__':
    for k in B:
        e, t = check(k)
        print(f'{k:22s} {t} {"OK" if not e else e}')
