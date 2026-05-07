# Disguises numbers by turning them into math expressions.
# Example: 42 becomes (42 ^ 31337) ^ 31337 — same value, harder to spot.
# Leaves True/False and very large numbers alone.

from __future__ import annotations

import ast
import random


class IntObfuscator(ast.NodeTransformer):
    """Replaces plain numbers with math that gives the same value."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        # Skip True/False (Python treats them as numbers internally).
        if isinstance(node.value, bool):
            return node
        
        # Only disguise numbers that aren't too big.
        if isinstance(node.value, int) and -(1 << 24) < node.value < (1 << 24):
            return self._obfuscate_int(node.value)
        return node

    def _obfuscate_int(self, n: int) -> ast.AST:
        """Pick a random trick to hide the number.

        0: Flip bits then flip back.  (n ^ mask) ^ mask == n
        1: Add then take it away.     (n + offset) - offset == n
        2: Double then halve.         (n << 1) >> 1 == n
        """
        choice = self.rng.randint(0, 2)

        if choice == 0:
            mask = self.rng.randint(1, 1 << 16)
            return ast.BinOp(
                left=ast.Constant(value=n ^ mask),
                op=ast.BitXor(),
                right=ast.Constant(value=mask),
            )

        if choice == 1:
            offset = self.rng.randint(1, 1 << 14)
            return ast.BinOp(
                left=ast.Constant(value=n + offset),
                op=ast.Sub(),
                right=ast.Constant(value=offset),
            )

        if n >= 0:
            return ast.BinOp(
                left=ast.BinOp(
                    left=ast.Constant(value=n),
                    op=ast.LShift(),
                    right=ast.Constant(value=1),
                ),
                op=ast.RShift(),
                right=ast.Constant(value=1),
            )

        return ast.Constant(value=n)
