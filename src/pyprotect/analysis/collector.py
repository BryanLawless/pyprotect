# Looks through a file's code and gathers information about names:
# what's imported, what's publicly available, what's used with a dot, etc.
# The renamer uses this to know which names are safe to change.

from __future__ import annotations

import ast


class IdentifierCollector(ast.NodeVisitor):

    def __init__(self) -> None:
        super().__init__()
        self.imported: set[str] = set()
        self.exported: set[str] = set()
        self.attr_access: set[str] = set()
        self.global_declarations: set[str] = set()
        self.has_star_import = False

    def visit_Import(self, node: ast.Import) -> None:
        """import foo, import foo.bar as baz"""
        for a in node.names:
            self.imported.add((a.asname or a.name).split(".")[0])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """from foo import bar, from foo import *"""
        for a in node.names:
            if a.name == "*":
                self.has_star_import = True
            else:
                self.imported.add(a.asname or a.name)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        """obj.something — remember 'something' so we don't change it."""
        self.attr_access.add(node.attr)
        self.generic_visit(node)

    def visit_Global(self, node: ast.Global) -> None:
        """global x, y"""
        self.global_declarations.update(node.names)

    def visit_Assign(self, node: ast.Assign) -> None:
        """Look for __all__ = [...] to find publicly available names."""
        for t in node.targets:
            if isinstance(t, ast.Name) and t.id == "__all__":
                if isinstance(node.value, (ast.List, ast.Tuple)):
                    for elt in node.value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            self.exported.add(elt.value)

        self.generic_visit(node)
