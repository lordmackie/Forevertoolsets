# Weapon speed is a field of the item row

Nov 25, 2026.

Weapon speed is the `speed` field of `data.json`'s items (the last field, weapons only), not parsed from the tooltip text. The page, `rank.js`, the Python tools and the addon generator all read it there. Rankings were unchanged by the move.

Consequence: whatever builds or refreshes the items must fill the field.
