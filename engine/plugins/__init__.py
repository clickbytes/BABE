"""One module per law, each with a manifest. See `engine/contract.py` for the contract.

[D-0004](../../decisions/D-0004.md) reserves eight slots, seven of them active at
first. Two are filled, and they are the same law twice: `gravity_newton` is exact
and slow, `gravity_tree` is approximate and fast. Keeping both is what makes the
opening angle of the tree a measured quantity rather than a setting.
"""
