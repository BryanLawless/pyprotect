# Adds fake if-statements that look real but never actually run.
# The trick: (x*x + x) is always even, so checking if it's odd
# is always false. The code inside never executes.

from __future__ import annotations

import ast
import random


class JunkInjector(ast.NodeTransformer):
    """Sprinkles fake code into functions to make them harder to follow."""

    def __init__(self, rng: random.Random, density: float = 0.15) -> None:
        self.rng = rng
        self.density = density  # How likely we are to add fake code after each line.

    def _opaque_false(self) -> ast.expr:
        """Build a condition that looks real but is always false."""
        x = self.rng.randint(2, 99)
        return ast.Compare(
            left=ast.BinOp(
                left=ast.BinOp(
                    left=ast.Constant(value=x * x + x),
                    op=ast.Mod(),
                    right=ast.Constant(value=2),
                ),
                op=ast.Add(),
                right=ast.Constant(value=0),
            ),
            ops=[ast.NotEq()],
            comparators=[ast.Constant(value=0)],
        )

    def _junk_body(self) -> list[ast.stmt]:
        """The useless code inside the fake branch — just prints nonsense."""
        return [ast.Expr(value=ast.Call(
            func=ast.Name(id="print", ctx=ast.Load()),
            args=[ast.Constant(value="x" * self.rng.randint(4, 10))],
            keywords=[],
        ))]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        """Scatter fake if-statements throughout the function."""
        self.generic_visit(node)
        new_body: list[ast.stmt] = []
        for stmt in node.body:
            new_body.append(stmt)
            if self.rng.random() < self.density:
                new_body.append(ast.If(
                    test=self._opaque_false(),
                    body=self._junk_body(),
                    orelse=[],
                ))
        node.body = new_body
        return node

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]
