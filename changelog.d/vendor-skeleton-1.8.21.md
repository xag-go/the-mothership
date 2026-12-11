bump: patch
- Vendors Skeleton Base 1.8.21 (6ff342c): the Python 3.12/3.13 fix of 1.8.19 is now local to `brain.py` (its own
  Path class), so importing `brain.py` no longer changes `pathlib.Path` for the whole program. Frugal-Bridge
  unchanged (745e0c5).
