# The Lua port mirrors the Python model function for function

Nov 2026 (addon milestone M4).

The addon's `Model/*.lua` is a function-for-function port of `site/calc/py`: same names, same arguments, same operand order, with Python's module globals as fields of `ns.Model`. Floating-point results depend on operand order, and a mirror can be compared line by line and proven bit-identical by the golden tests.

The planned "explicit ctx" refactor of the Python model was deliberately not done. A mirror of the existing structure turned out easier to compare, and the golden runs show no hidden-state leakage between calls.

Consequence: any change to `site/calc/py` must be mirrored in `Model/*.lua`.
