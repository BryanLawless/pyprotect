# Looks at all the Python files in a project and figures out which
# names can be safely changed without breaking anything.

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

from pyprotect.naming import builtin_names

# Folders we always skip when scanning.
DEFAULT_WALK_EXCLUDES: set[str] = {
    "__pycache__", ".git", ".hg", ".svn", ".tox", ".venv", "venv", "env",
    ".env", "node_modules", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "build", "dist", ".eggs", "site-packages",
}


def discover_python_files(root: Path, excludes: set[str]) -> list[Path]:
    """Find all Python files in a folder, skipping excluded folders."""
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in excludes and not d.startswith(".")]
        for fname in filenames:
            if fname.endswith(".py"):
                out.append(Path(dirpath) / fname)
    return sorted(out)


def relative_module_path(file_path: Path, root: Path) -> str:
    """Turn a file path into a Python-style dotted name.

    /root/pkg/sub/mod.py -> pkg.sub.mod
    /root/pkg/__init__.py -> pkg
    """
    rel = file_path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


class ProjectAnalyzer:
    """Gathers information about names from every file in the project."""

    def __init__(self, files: list[Path], project_root: Path, preserve_public: bool = True) -> None:
        self.files = files
        self.root = project_root
        self.preserve_public = preserve_public

        # Module paths like "myapp.utils.helpers".
        self.project_modules: set[str] = {
            relative_module_path(f, project_root) for f in files
        }

        self.project_defined: set[str] = set()    # Names defined at the top level of any file.
        self.external_imported: set[str] = set()   # Names brought in from outside the project.
        self.attr_names: set[str] = set()          # Names used after a dot (like obj.name).
        self.exported: set[str] = set()            # Names listed in any __all__.
        self.string_literals: set[str] = set()     # Strings that look like they could be names.
        self.parsed: dict[Path, ast.AST] = {}      # The parsed code for each file.

    def analyze(self) -> None:
        """Read every file and gather all the names."""
        for f in self.files:
            try:
                with open(f, "r", encoding="utf-8") as file_handler:
                    src = file_handler.read()
                tree = ast.parse(src, filename=str(f))
            except (SyntaxError, UnicodeDecodeError) as e:
                print(f"skipping {f}: {e}", file=sys.stderr)
                continue
            self.parsed[f] = tree
            self._analyze_tree(tree)

    def _is_internal_import(self, module_name: str | None, level: int) -> bool:
        """Check if an import comes from inside this project."""
        if level > 0:
            return True
        if not module_name:
            return False
        parts = module_name.split(".")
        for i in range(len(parts), 0, -1):
            if ".".join(parts[:i]) in self.project_modules:
                return True
        return False

    def _analyze_tree(self, tree: ast.AST) -> None:
        """Extract names from one file's code."""

        # Names defined at the top level.
        for stmt in tree.body:  # type: ignore[attr-defined]
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.project_defined.add(stmt.name)
            elif isinstance(stmt, ast.Assign):
                for t in stmt.targets:
                    if isinstance(t, ast.Name):
                        self.project_defined.add(t.id)
                    elif isinstance(t, (ast.Tuple, ast.List)):
                        for elt in t.elts:
                            if isinstance(elt, ast.Name):
                                self.project_defined.add(elt.id)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                self.project_defined.add(stmt.target.id)

        # Look through the whole file for imports, dot-access names, __all__, and strings.
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    top = a.name.split(".")[0]
                    if top not in self.project_modules and not any(
                            m.startswith(top + ".") for m in self.project_modules):
                        self.external_imported.add(a.asname or top)

            elif isinstance(node, ast.ImportFrom):
                if not self._is_internal_import(node.module, node.level):
                    for a in node.names:
                        if a.name != "*":
                            self.external_imported.add(a.asname or a.name)

            elif isinstance(node, ast.Attribute):
                self.attr_names.add(node.attr)

            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "__all__":
                        if isinstance(node.value, (ast.List, ast.Tuple)):
                            for elt in node.value.elts:
                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                    self.exported.add(elt.value)

            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                v = node.value
                # Strings that look like names might be used to access things at runtime.
                if v.isidentifier() and len(v) < 64:
                    self.string_literals.add(v)

    def renameable_names(self) -> set[str]:
        """Get names that can be safely changed without breaking anything."""
        unsafe = (
            builtin_names()
            | self.external_imported
            | self.attr_names
            | self.string_literals
        )
        if self.preserve_public:
            unsafe |= self.exported

        return {
            name for name in self.project_defined
            if name not in unsafe
            and not (name.startswith("__") and name.endswith("__"))
        }
