# Replaces variable, function, and class names with random gibberish.
#
# IdentifierRenamer: for single files.
# ProjectRenamer: for multi-file projects (also updates imports to match).
# build_rename_map(): figures out which names are safe to change.

from __future__ import annotations

import ast
import random

from pyprotect.analysis.collector import IdentifierCollector
from pyprotect.naming import builtin_names, opaque_name


class IdentifierRenamer(ast.NodeTransformer):
    """Swaps out names using an old-to-new lookup table."""

    def __init__(self, mapping: dict[str, str]) -> None:
        self.map = mapping

    def _rename(self, name: str) -> str:
        """Look up a name's replacement. Returns the original if there isn't one."""
        return self.map.get(name, name)

    def visit_Name(self, node: ast.Name) -> ast.Name:
        """Replace a variable name."""
        node.id = self._rename(node.id)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        """Replace the function name and its parameter names."""
        node.name = self._rename(node.name)
        for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs:
            a.arg = self._rename(a.arg)
        if node.args.vararg:
            node.args.vararg.arg = self._rename(node.args.vararg.arg)
        if node.args.kwarg:
            node.args.kwarg.arg = self._rename(node.args.kwarg.arg)
        self.generic_visit(node)
        return node

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        """Replace the class name."""
        node.name = self._rename(node.name)
        self.generic_visit(node)
        return node

    def visit_arg(self, node: ast.arg) -> ast.arg:
        """Replace a function argument name."""
        node.arg = self._rename(node.arg)
        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        """Replace the variable name in 'except Error as e'."""
        if node.name:
            node.name = self._rename(node.name)
        self.generic_visit(node)
        return node

    def visit_Global(self, node: ast.Global) -> ast.Global:
        """Replace names in 'global x, y'."""
        node.names = [self._rename(n) for n in node.names]
        return node

    def visit_Nonlocal(self, node: ast.Nonlocal) -> ast.Nonlocal:
        """Replace names in 'nonlocal x, y'."""
        node.names = [self._rename(n) for n in node.names]
        return node


class ProjectRenamer(IdentifierRenamer):
    """Like IdentifierRenamer but also updates import statements to match.

    'from .module import old_name' becomes 'from .module import new_name as new_name'
    """

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.ImportFrom:
        """Update imported names so they match the new names."""
        for a in node.names:
            if a.name != "*":
                renamed = self._rename(a.name)
                if renamed != a.name:
                    if a.asname is None:
                        a.name = renamed
                        a.asname = renamed
                    else:
                        a.name = renamed
                        a.asname = self._rename(a.asname)
        return node


def build_rename_map(tree: ast.AST,
                     rng: random.Random,
                     zalgo_density: int = 0) -> dict[str, str]:
    """Figure out which names are safe to change and pick replacements."""

    # Gather all the names and how they're used.
    coll = IdentifierCollector()
    coll.visit(tree)

    # Names that must stay the same (built-ins, imports, etc.).
    safe = builtin_names() | coll.imported | coll.exported | coll.attr_access

    # Find all names we can safely change.
    candidates: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in safe:
            candidates.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name not in safe and not node.name.startswith("__"):
                candidates.add(node.name)
            for a in node.args.args + node.args.kwonlyargs + node.args.posonlyargs:
                if a.arg not in safe:
                    candidates.add(a.arg)
        elif isinstance(node, ast.ClassDef):
            if node.name not in safe and not node.name.startswith("__"):
                candidates.add(node.name)

    # Never touch special __double_underscore__ names.
    candidates = {
        c for c in candidates
        if not (c.startswith("__") and c.endswith("__"))
    }

    # Pick a random replacement for each name.
    used: set[str] = set()
    return {c: opaque_name(rng, used, zalgo_density) for c in candidates}
