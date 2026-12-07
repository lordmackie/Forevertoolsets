# The #1 weapon pick is held unless beaten by more than 0.5%

Owner's decision, Nov 27, 2026 (formerly model-fixes 04).

The current #1 simulated weapon stays #1 unless a challenger beats it by more than 0.5% in sim DPS (threat for tanks). Near-ties were flipping between runs, for example Feral tank 46 at 368.4 vs 368.5.

Follow-up decisions:

- **Decision 10:** Arms Warrior 30 and Beast Mastery 30 stay listed as "not settled". Their swaps carry no hit or expertise (Tusken Helm vs Veteran's Chain Helm, Talisman of Arathor vs Worgenbane Talisman), and the output is the same every run. See model-fixes ticket 10.
- **Decision 11:** the current pick is always simulated while it is still an item, even outside the top 8/10 by score. Feral tank 46/50's held picks had dropped out of the top 10 every other round and flipped.
- **Decision 12:** within one run, every weapon that has been #1 in an earlier round is simulated too (`--seen`). Feral tank 50's Thorium Greatmace beat the held Taran Icebreaker by 0.52%, then fell out of the top 10 under the weights it caused.
