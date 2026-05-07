# Public imports for all scrambling steps.
# Each step lives in its own file but can be imported from here.

from pyprotect.passes.strings import StringObfuscator, make_string_decoder_ast
from pyprotect.passes.numbers import IntObfuscator
from pyprotect.passes.junk import JunkInjector
from pyprotect.passes.rename import (
    IdentifierRenamer,
    ProjectRenamer,
    build_rename_map,
)
from pyprotect.passes.wrap import wrap_marshal

__all__ = [
    "StringObfuscator",
    "make_string_decoder_ast",
    "IntObfuscator",
    "JunkInjector",
    "IdentifierRenamer",
    "ProjectRenamer",
    "build_rename_map",
    "wrap_marshal",
]
