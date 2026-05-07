# Hides every string in the code behind an encoded blob.
# Each string gets its own key so figuring out one doesn't reveal the rest.
# The string is scrambled, compressed, then turned into unreadable text.

from __future__ import annotations

import ast
import base64
import textwrap
import zlib

# A constant used to make each string's key different from the others.
_KEY_MIXER = 0x9E3779B97F4A7C15


def _derive_key(master: int, idx: int) -> bytes:
    """Create a unique scrambling key for each string."""
    k = (master * _KEY_MIXER + idx) & 0xFFFFFFFFFFFFFFFF
    return k.to_bytes(8, "little")


def _encode_string(plaintext: str, idx: int, master: int) -> str:
    """Scramble, compress, and encode a string into unreadable text."""
    key = _derive_key(master, idx)
    raw = plaintext.encode("utf-8")
    xored = bytes(c ^ key[i % 8] for i, c in enumerate(raw))
    return base64.b85encode(zlib.compress(xored, 9)).decode("ascii")


class StringObfuscator(ast.NodeTransformer):
    """Replaces readable strings with encoded blobs that get decoded at runtime."""

    def __init__(self, decoder_name: str, master_key: int) -> None:
        self.decoder = decoder_name
        self.master = master_key
        self._idx = 0

    def _next_idx(self) -> int:
        """Get the next number to identify this string."""
        i = self._idx
        self._idx += 1
        return i

    def _make_call(self, s: str) -> ast.Call:
        """Build the code for: decoder("blob", index)"""
        idx = self._next_idx()
        encoded = _encode_string(s, idx, self.master)
        return ast.Call(
            func=ast.Name(id=self.decoder, ctx=ast.Load()),
            args=[ast.Constant(value=encoded), ast.Constant(value=idx)],
            keywords=[],
        )

    def _strip_docstring(self, node: ast.AST) -> None:
        """Remove the description text from a function, class, or module."""
        body = node.body  # type: ignore[attr-defined]
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            body[:] = body[1:]
            if not body:
                body.append(ast.Pass())

    def visit_Module(self, node: ast.Module) -> ast.Module:
        """Remove the module's description text."""
        if (node.body and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)):
            node.body = node.body[1:]
        self.generic_visit(node)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self._strip_docstring(node)
        self.generic_visit(node)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        self._strip_docstring(node)
        self.generic_visit(node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self._strip_docstring(node)
        self.generic_visit(node)
        return node

    def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.ImportFrom:
        """Leave imports alone — they need to stay readable."""
        return node

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.JoinedStr:
        """For f-strings, only encode the parts inside {braces}, not the rest."""
        for v in node.values:
            if isinstance(v, ast.FormattedValue):
                v.value = self.visit(v.value)
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        """Replace any non-empty string with an encoded version."""
        if isinstance(node.value, str) and node.value:
            return self._make_call(node.value)
        return node


def make_string_decoder_ast(name: str,
                            master_key: int,
                            b64_alias: str,
                            zlib_alias: str) -> list[ast.stmt]:
    """Build the function that decodes strings when the code runs.

    Created as code so the other scrambling steps can also rename its parts.
    """
    src = textwrap.dedent(f"""\
        import base64 as {b64_alias}
        import zlib as {zlib_alias}
        def {name}(s, idx, _m={master_key}, _x={_KEY_MIXER}):
            k = (_m * _x + idx) & 0xFFFFFFFFFFFFFFFF
            kb = k.to_bytes(8, 'little')
            raw = {zlib_alias}.decompress({b64_alias}.b85decode(s))
            return bytes(c ^ kb[i % 8] for i, c in enumerate(raw)).decode('utf-8')
    """)
    return ast.parse(src).body
