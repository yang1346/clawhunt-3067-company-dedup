"""Shared pytest fixtures for order #3067.

The package under test lives in ``solution/p3067`` (identical in the project
repository and in the delivery tree), so it is importable from a clean checkout
without installing anything.  The tests must be runnable from **both** roots the
README documents -- the project repository and the delivery tree -- so which
directory plays the "project root" is decided by where the sources actually are:

* ``solution/p3067`` exists next to ``tests/``  -> this is the repository root;
* it does not (the delivery tree keeps the same layout) -> the safe default is
  still this directory; the README contract test then checks the assembly's
  pointers against the tree it is really running in.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE
SOLUTION = PROJECT / "solution"
for candidate in (SOLUTION, PROJECT):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

