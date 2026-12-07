# Hit and expertise get one weight below the cap and one above it

Owner's decisions, Nov 28, 2026 (model-fixes 05).

Hit and expertise have hard caps, so each gets two weights: below the cap (the slope from cap-2 to the cap) and above it (cap to cap+2). An item's capped stat counts at the below-cap weight only as far as the published set's other picks leave room, and the rest at the above-cap weight.

Only hit and expertise are treated this way. Mana stats, defense's crit part, the cast-time floor and the white-crit cap stay linear.

Between rounds, `settle` blends the stored set 50/50 ("option B"). Capped stats skip the circle mean of ADR-0005.
