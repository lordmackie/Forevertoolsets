# The Gear Finder's stat weights come from the Build Calculator's model

Since Nov 25, 2026.

Every spec's stat weights are measured by running the Build Calculator's model on that spec wearing the Gear Finder's own picks, so the Gear Finder, the calculator and the DPS Charts share one model.

This replaced an older simulation with its own simplified formulas on a made-up character, a separate Paladin sim with guessed ratios, and a Hunter re-pick loop. That code is in git history before Nov 25, 2026.

Consequence: any model change can move the weights and the weapon picks, so they must be rerun after one.
