# Scrambles an entire Python project at once.
# Uses one shared name list so the same name gets the same
# replacement everywhere. This keeps imports between files working.

from __future__ import annotations

import ast
import os
import random
import secrets
import shutil
import sys
from pathlib import Path
from typing import Any

from pyprotect.analysis.project import (
    DEFAULT_WALK_EXCLUDES,
    ProjectAnalyzer,
    discover_python_files,
)
from pyprotect.naming import builtin_names, opaque_name
from pyprotect.passes import (
    IntObfuscator,
    JunkInjector,
    ProjectRenamer,
    StringObfuscator,
    make_string_decoder_ast,
    wrap_marshal,
)


def _transform_file(tree: ast.AST,
                    rename_map: dict[str, str],
                    preserved_names: set[str],
                    rng: random.Random,
                    *,
                    do_strings: bool,
                    do_numbers: bool,
                    do_junk: bool,
                    do_rename: bool,
                    do_wrap: bool,
                    do_encrypt: bool,
                    wrap_layers: int,
                    zalgo_density: int) -> str:
    """Apply all the scrambling steps to one file using the shared name list."""

    string_names_to_skip: set[str] = set()

    # 1. Hide strings.
    if do_strings:
        decoder_name = "_d" + "".join(rng.choices("0123456789abcdef", k=8))
        b64_alias = "_b" + "".join(rng.choices("0123456789abcdef", k=8))
        zlib_alias = "_z" + "".join(rng.choices("0123456789abcdef", k=8))
        master_key = rng.randint(1, (1 << 64) - 1)

        StringObfuscator(decoder_name, master_key).visit(tree)
        decoder_nodes = make_string_decoder_ast(
            decoder_name, master_key, b64_alias, zlib_alias)

        insert_at = 0
        for i, stmt in enumerate(tree.body):  # type: ignore[attr-defined]
            if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
                insert_at = i + 1
            else:
                break
        tree.body[insert_at:insert_at] = decoder_nodes  # type: ignore[attr-defined]

        # Keep these names as-is so the decoder still works.
        string_names_to_skip = {decoder_name, b64_alias, zlib_alias}

    # 2. Disguise numbers as math expressions.
    if do_numbers:
        IntObfuscator(rng).visit(tree)

    # 3. Insert fake code that never actually runs.
    if do_junk:
        JunkInjector(rng).visit(tree)

    # 4. Replace variable/function/class names with gibberish.
    if do_rename:
        local_map = dict(rename_map)
        skip = builtin_names() | preserved_names | string_names_to_skip
        used_local: set[str] = set(local_map.values())

        def add_local(name: str) -> None:
            """Add a name to be renamed, if it's safe to do so."""
            if name in skip or name in local_map:
                return
            if name.startswith("__") and name.endswith("__"):
                return
            local_map[name] = opaque_name(rng, used_local, zalgo_density)

        # Gather all names defined in this file.
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs:
                    add_local(a.arg)
                if node.args.vararg:
                    add_local(node.args.vararg.arg)
                if node.args.kwarg:
                    add_local(node.args.kwarg.arg)
            elif isinstance(node, ast.Name):
                add_local(node.id)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                add_local(node.name)

        ProjectRenamer(local_map).visit(tree)

    # Convert the modified code tree back into text.
    ast.fix_missing_locations(tree)
    out = ast.unparse(tree)

    # 5. Pack the code into a self-extracting wrapper.
    if do_wrap:
        for _ in range(wrap_layers):
            out = wrap_marshal(out, rng, zalgo_density, encrypt=do_encrypt)

    return out


def obfuscate_project(src_root: Path,
                      dst_root: Path,
                      *,
                      excludes: set[str] | None = None,
                      do_strings: bool = True,
                      do_rename: bool = True,
                      do_numbers: bool = True,
                      do_junk: bool = True,
                      do_wrap: bool = True,
                      do_encrypt: bool = False,
                      wrap_layers: int = 1,
                      zalgo_density: int = 300,
                      preserve_public: bool = True,
                      seed: int | None = None,
                      copy_others: bool = True,
                      verbose: bool = False) -> dict[str, Any]:
    """Scramble every .py file and save the results to dst_root."""

    effective_excludes: set[str] = (
        DEFAULT_WALK_EXCLUDES if excludes is None else excludes
    )

    if seed is None:
        seed = secrets.randbits(64)
    rng = random.Random(seed)

    # Discover all Python files in the project.
    py_files = discover_python_files(src_root, effective_excludes)
    if verbose:
        print(f"[*] found {len(py_files)} Python files under {src_root}",
              file=sys.stderr)

    # Look through all files to understand the project structure.
    analyzer = ProjectAnalyzer(py_files, src_root, preserve_public=preserve_public)
    analyzer.analyze()

    if verbose:
        print(f"[*] {len(analyzer.project_defined)} project-defined names, "
              f"{len(analyzer.external_imported)} external imports, "
              f"{len(analyzer.attr_names)} attribute names, "
              f"{len(analyzer.exported)} __all__ exports",
              file=sys.stderr)

    # Decide which names to replace and what to replace them with.
    rename_map: dict[str, str] = {}
    preserved_names: set[str] = set()
    if do_rename:
        candidates = analyzer.renameable_names()
        preserved_names = analyzer.project_defined - candidates
        used: set[str] = set()
        for name in sorted(candidates):
            rename_map[name] = opaque_name(rng, used, zalgo_density)
        if verbose:
            print(f"[*] renaming {len(rename_map)} project-wide names, "
                  f"preserving {len(preserved_names)}", file=sys.stderr)

    dst_root.mkdir(parents=True, exist_ok=True)
    stats: dict[str, Any] = {
        "py_obfuscated": 0,
        "py_skipped": 0,
        "other_copied": 0,
        "total_in": 0,
        "total_out": 0,
    }

    # Scramble each Python file and write it out.
    for src_file in py_files:
        rel = src_file.relative_to(src_root)
        dst_file = dst_root / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)

        if src_file not in analyzer.parsed:
            shutil.copy2(src_file, dst_file)
            stats["py_skipped"] += 1
            continue

        try:
            obf = _transform_file(
                analyzer.parsed[src_file],
                rename_map,
                preserved_names,
                rng,
                do_strings=do_strings,
                do_numbers=do_numbers,
                do_junk=do_junk,
                do_rename=do_rename,
                do_wrap=do_wrap,
                do_encrypt=do_encrypt,
                wrap_layers=wrap_layers,
                zalgo_density=zalgo_density,
            )
        except Exception as e:
            print(f"[!] {src_file}: transform failed ({e}), copying as-is",
                  file=sys.stderr)
            shutil.copy2(src_file, dst_file)
            stats["py_skipped"] += 1
            continue

        with open(dst_file, "w", encoding="utf-8") as f:
            f.write(obf)
        stats["py_obfuscated"] += 1
        stats["total_in"] += src_file.stat().st_size
        stats["total_out"] += dst_file.stat().st_size
        if verbose:
            print(f"  + {rel}", file=sys.stderr)

    # Copy non-Python files as they are (images, configs, etc.).
    if copy_others:
        for dirpath, dirnames, filenames in os.walk(src_root):
            dirnames[:] = [d for d in dirnames if d not in effective_excludes
                           and not d.startswith(".")]
            for fname in filenames:
                if fname.endswith(".py"):
                    continue
                src = Path(dirpath) / fname
                rel = src.relative_to(src_root)
                dst = dst_root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                stats["other_copied"] += 1

    return stats
