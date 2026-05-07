# Creates short random replacement names, optionally with glitch effects.
# Also has the list of names that should never be changed.

from __future__ import annotations

import builtins as _builtins
import keyword
import random

from pyprotect.naming.zalgo import zalgoize

# Characters used as the starting letters of each random name.
_SHORT_BASES = list("_qxzo")


def _validate_name(name: str) -> bool:
    """Check if Python will accept this as a valid name."""
    try:
        compile(f"{name} = 1\n{name}", "<t>", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


def opaque_name(rng: random.Random, used: set[str], zalgo_density: int = 0) -> str:
    """Create a unique random name like _qx3a7f. Add glitch effects if density > 0."""
    while True:
        length = rng.randint(2, 3)
        n = "_" + "".join(rng.choices(_SHORT_BASES, k=length))
        n += "".join(rng.choices("0123456789abcdef", k=4))

        if n in used or not _validate_name(n):
            continue

        used.add(n)
        return zalgoize(n, zalgo_density, rng) if zalgo_density > 0 else n


def builtin_names() -> set[str]:
    """Names that must never be changed (built-in functions, keywords, special names)."""
    return set(dir(_builtins)) | set(keyword.kwlist) | {
        "self", "cls", "__init__", "__new__", "__del__", "__repr__",
        "__str__", "__bytes__", "__format__", "__hash__", "__bool__",
        "__call__", "__len__", "__getitem__", "__setitem__", "__delitem__",
        "__iter__", "__next__", "__contains__", "__enter__", "__exit__",
        "__aiter__", "__anext__", "__aenter__", "__aexit__",
        "__add__", "__sub__", "__mul__", "__truediv__", "__floordiv__",
        "__mod__", "__pow__", "__eq__", "__ne__", "__lt__", "__le__",
        "__gt__", "__ge__", "__getattr__", "__setattr__", "__delattr__",
        "__getattribute__", "__name__", "__main__", "__doc__", "__file__",
        "__class__", "__dict__", "__module__", "__qualname__",
        "__all__", "__version__", "__author__",
    }
