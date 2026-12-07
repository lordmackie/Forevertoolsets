# The weights loop always starts from the committed data.json

Owner's decisions, Nov 27, 2026 (model-fixes 04).

`regen.py`'s weights stage always starts from the committed weights and picks (`git show HEAD:site/gear/data.json`), with the working tree's items, never from what an earlier run left. Two runs from the same inputs then give byte-identical `data.json` and addon data. A run from another starting `data.json` can land slightly elsewhere; model-fixes 04's PR shows how close.

On a circle, or after 5 rounds, the stage runs one more stat-weights pass on the final picks, so the published weights describe the published picks. It prints what circled or did not settle, and does not fail for it.
