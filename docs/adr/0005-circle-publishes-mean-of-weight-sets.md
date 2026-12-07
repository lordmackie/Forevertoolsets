# A circle of picks publishes the mean of its weight sets

Owner's decision, Nov 27, 2026 (model-fixes 04).

Picks and weights are iterated until they agree. When they loop instead (a circle), the published weights are the mean of the circle's weight sets, each distinct set counted once (sets equal at 3 decimals are the same). This way the result doesn't depend on where the circle was entered.

Capped stats (hit and expertise, ADR-0008) skip this mean: in a circle they come from the state whose picks sort first.
