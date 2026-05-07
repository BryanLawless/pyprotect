# Scrambles a single Python file to make it hard to read.
#
# Steps (in order):
# 1. Hide strings
# 2. Disguise numbers
# 3. Insert fake code
# 4. Replace names with gibberish
# 5. Pack into a self-extracting wrapper (can be layered)
#
# Each step can be turned on or off.

from __future__ import annotations

import ast
import random
import secrets
import string

from pyprotect.passes import (
    IntObfuscator,
    JunkInjector,
    StringObfuscator,
    IdentifierRenamer,
    build_rename_map,
    make_string_decoder_ast,
    wrap_marshal,
)


def obfuscate(source: str,
              *,
              do_strings: bool = True,
              do_rename: bool = True,
              do_numbers: bool = True,
              do_junk: bool = True,
              do_wrap: bool = True,
              do_encrypt: bool = False,
              wrap_layers: int = 1,
              zalgo_density: int = 300,
              seed: int | None = None) -> str:
    """Scramble the source code. Same seed = same output."""

    if seed is None:
        seed = secrets.randbits(64)
    rng = random.Random(seed)

    tree = ast.parse(source)

    # 1. Hide strings.
    if do_strings:
        decoder_name = "_d" + "".join(rng.choices(string.hexdigits.lower(), k=8))
        b64_alias = "_b" + "".join(rng.choices(string.hexdigits.lower(), k=8))
        zlib_alias = "_z" + "".join(rng.choices(string.hexdigits.lower(), k=8))
        master_key = rng.randint(1, (1 << 64) - 1)

        StringObfuscator(decoder_name, master_key).visit(tree)
        decoder_nodes = make_string_decoder_ast(
            decoder_name, master_key, b64_alias, zlib_alias)

        # Place the decoder right after any __future__ imports.
        insert_at = 0
        for i, stmt in enumerate(tree.body):
            if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
                insert_at = i + 1
            else:
                break
        tree.body[insert_at:insert_at] = decoder_nodes

    # 2. Disguise numbers as math expressions.
    if do_numbers:
        IntObfuscator(rng).visit(tree)

    # 3. Insert fake code that never actually runs.
    if do_junk:
        JunkInjector(rng).visit(tree)

    # 4. Replace variable/function/class names with gibberish.
    if do_rename:
        mapping = build_rename_map(tree, rng, zalgo_density)
        IdentifierRenamer(mapping).visit(tree)

    # Convert the modified code tree back into text.
    ast.fix_missing_locations(tree)
    out = ast.unparse(tree)

    # 5. Pack into a self-extracting wrapper. Add encryption if enabled.
    if do_wrap:
        for _ in range(wrap_layers):
            out = wrap_marshal(out, rng, zalgo_density, encrypt=do_encrypt)

    return out
