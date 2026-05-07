# Adds glitchy stacking characters onto names to make them look corrupted.
# Uses special combining characters that stack on top of letters.
# Filters out any that would make Python reject the name.

from __future__ import annotations

import random
import unicodedata


def _build_combiner_pool() -> list[int]:
    """Find which stacking characters Python will accept in names."""
    candidates: list[int] = []
    candidates.extend(range(0x0300, 0x036F))

    pool: list[int] = []
    for c in candidates:
        ch = chr(c)

        # Skip if the character changes when normalized.
        if unicodedata.normalize("NFKC", ch) != ch:
            continue

        # Skip if Python won't allow it in a name.
        try:
            compile(f"q{ch} = 1\nq{ch}", "<t>", "exec")
        except (SyntaxError, ValueError):
            continue

        pool.append(c)

    return pool


# Calculated once when the module loads.
_ALL_COMBINERS: list[int] = _build_combiner_pool()

# Remembered results: which stacking characters work with each letter.
# Some letter+character combos merge into one character, which breaks things.
_COMBINER_CACHE: dict[str, list[int]] = {}


def _combiners_for(base_char: str) -> list[int]:
    """Get stacking characters that won't merge with this letter."""
    if base_char not in _COMBINER_CACHE:
        _COMBINER_CACHE[base_char] = [
            c for c in _ALL_COMBINERS
            if unicodedata.normalize("NFKC", base_char + chr(c))
               == base_char + chr(c)
        ]

    return _COMBINER_CACHE[base_char]


def zalgoize(name: str, density: int, rng: random.Random) -> str:
    """Pile glitchy characters on top of every letter in the name."""
    if density <= 0:
        return name

    out: list[str] = []
    for ch in name:
        out.append(ch)
        valid = _combiners_for(ch) or _ALL_COMBINERS
        out.extend(chr(c) for c in rng.choices(valid, k=density))

    return unicodedata.normalize("NFKC", "".join(out))
