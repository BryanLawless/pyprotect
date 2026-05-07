# Packs the code into a wrapper that unpacks and runs itself.
# The code is compressed and turned into unreadable text.
#
# With encryption on, the packed code is also locked with a secret key.
# That key is broken into 8 pieces and each piece is hidden behind a mask.
# 12 fake pieces are mixed in and everything is shuffled randomly.
# Someone trying to crack it would have to figure out which pieces are
# real, undo the masks, and combine them — not easy.
#
# Without encryption, it just compresses and encodes the code.

from __future__ import annotations

import base64
import os
import random
import zlib

from pyprotect.naming import opaque_name
from pyprotect.naming.zalgo import zalgoize

_COMMENTS_PER_BREAK = 4
_PAYLOAD_CHUNKS = 10
_KEY_PIECES = 8
_DECOY_COUNT = 12


def _zalgo_comment(rng: random.Random, density: int) -> str:
    """One comment line filled with glitchy-looking text."""
    length = rng.randint(30, 80)
    base = "".join(rng.choices("abcdefghijklmnopqrstuvwxyz_", k=length))
    return "# " + zalgoize(base, density, rng)


def _flood(rng: random.Random, density: int, count: int = _COMMENTS_PER_BREAK) -> str:
    """A block of glitchy comments to pad the output. Empty if turned off."""
    if density <= 0:
        return ""
    return "\n".join(_zalgo_comment(rng, density) for _ in range(count))


def _xor_bytes(data: bytes, key: bytes) -> bytes:
    """Scramble data by flipping bits with a repeating key."""
    return bytes(d ^ key[i % len(key)] for i, d in enumerate(data))


def _split_key(key: bytes, num_pieces: int) -> list[tuple[bytes, bytes]]:
    """Break a key into pieces so no single piece reveals the original.

    Returns (hidden_piece, mask) pairs. Combine all unmasked pieces to get the key back.
    """
    piece_size = len(key)
    pieces: list[bytes] = []

    running = key
    for _ in range(num_pieces - 1):
        piece = os.urandom(piece_size)
        pieces.append(piece)
        running = _xor_bytes(running, piece)

    pieces.append(running)

    result: list[tuple[bytes, bytes]] = []
    for piece in pieces:
        mask = os.urandom(piece_size)
        masked = _xor_bytes(piece, mask)
        result.append((masked, mask))

    return result


def wrap_marshal(source: str, rng: random.Random, zalgo_density: int = 0,
                 encrypt: bool = False) -> str:
    """Pack the source code into a self-running wrapper, with optional encryption."""

    raw_payload = zlib.compress(source.encode("utf-8"), 9)

    # Lock it with a key if encryption is on.
    enc_key: bytes | None = None
    key_parts: list[tuple[bytes, bytes]] = []
    if encrypt:
        enc_key = os.urandom(32)
        raw_payload = _xor_bytes(raw_payload, enc_key)
        key_parts = _split_key(enc_key, _KEY_PIECES)

    encoded_payload = base64.b85encode(raw_payload)

    used: set[str] = set()

    def n() -> str:
        return opaque_name(rng, used, zalgo_density)

    b64m, zlm = n(), n()

    out: list[str] = []

    # File header.
    out.append("# -*- coding: utf-8 -*-")
    out.append(_flood(rng, zalgo_density, 6))

    # Imports.
    out.append(f"import base64 as {b64m}")
    out.append(_flood(rng, zalgo_density))
    out.append(f"import zlib as {zlm}")
    out.append(_flood(rng, zalgo_density))

    # If encrypting, scatter key pieces and fakes throughout the file.
    piece_vars: list[str] = []
    mask_vars: list[str] = []

    if encrypt:
        decoy_vars: list[str] = []

        for _ in key_parts:
            piece_vars.append(n())
            mask_vars.append(n())

        for _ in range(_DECOY_COUNT):
            decoy_vars.append(n())

        # Mix all the real and fake pieces together in random order.
        assignments: list[str] = []
        for i, (masked, mask) in enumerate(key_parts):
            assignments.append(f"{piece_vars[i]} = {masked!r}")
            assignments.append(f"{mask_vars[i]} = {mask!r}")
        for dv in decoy_vars:
            assignments.append(f"{dv} = {os.urandom(32)!r}")

        rng.shuffle(assignments)

        for assignment in assignments:
            out.append(_flood(rng, zalgo_density, rng.randint(2, 5)))
            out.append(assignment)

        out.append(_flood(rng, zalgo_density))

    # Break the encoded code into several pieces.
    chunk_size = max(1, len(encoded_payload) // _PAYLOAD_CHUNKS)
    chunk_names: list[str] = []
    for i in range(0, len(encoded_payload), chunk_size):
        chunk = encoded_payload[i:i + chunk_size]
        cn = n()
        chunk_names.append(cn)
        out.append(f"{cn} = {chunk!r}")
        out.append(_flood(rng, zalgo_density))

    # Put the pieces back together.
    payload_var = n()
    out.append(f"{payload_var} = b''.join(")
    out.append(_flood(rng, zalgo_density, 2))
    out.append("[")
    for cn in chunk_names:
        out.append(_flood(rng, zalgo_density, rng.randint(1, 3)))
        out.append(f"{cn},")
    out.append(_flood(rng, zalgo_density, 2))
    out.append("]")
    out.append(_flood(rng, zalgo_density, 2))
    out.append(")")
    out.append(_flood(rng, zalgo_density))

    # Decode from the text format back to raw data.
    decoded_var = n()
    out.append(f"{decoded_var} = (")
    out.append(_flood(rng, zalgo_density))
    out.append(f"{b64m}.b85decode(")
    out.append(_flood(rng, zalgo_density))
    out.append(f"{payload_var}")
    out.append(_flood(rng, zalgo_density))
    out.append("))")
    out.append(_flood(rng, zalgo_density))

    # If encrypted, reassemble the key and unlock the code.
    if encrypt:
        # Helper to combine two pieces of the key.
        xor_func = n()
        out.append(f"def {xor_func}(a, b):")
        out.append(_flood(rng, zalgo_density, 2))
        out.append(f"    return bytes(x ^ y for x, y in zip(a, b))")
        out.append(_flood(rng, zalgo_density))

        # Helper to unlock the code using the reassembled key.
        xor_repeat = n()
        out.append(f"def {xor_repeat}(data, key):")
        out.append(_flood(rng, zalgo_density, 2))
        out.append(f"    return bytes(data[i] ^ key[i % len(key)] for i in range(len(data)))")
        out.append(_flood(rng, zalgo_density))

        # Reveal each hidden key piece.
        unmasked_vars: list[str] = []
        for i in range(_KEY_PIECES):
            uv = n()
            unmasked_vars.append(uv)
            out.append(f"{uv} = (")
            out.append(_flood(rng, zalgo_density))
            out.append(f"{xor_func}(")
            out.append(_flood(rng, zalgo_density))
            out.append(f"{piece_vars[i]},")
            out.append(_flood(rng, zalgo_density))
            out.append(f"{mask_vars[i]}")
            out.append(_flood(rng, zalgo_density))
            out.append("))")
            out.append(_flood(rng, zalgo_density))

        # Combine all the pieces to rebuild the full key.
        key_var = unmasked_vars[0]
        for i in range(1, len(unmasked_vars)):
            new_key_var = n()
            out.append(f"{new_key_var} = (")
            out.append(_flood(rng, zalgo_density))
            out.append(f"{xor_func}(")
            out.append(_flood(rng, zalgo_density))
            out.append(f"{key_var},")
            out.append(_flood(rng, zalgo_density))
            out.append(f"{unmasked_vars[i]}")
            out.append(_flood(rng, zalgo_density))
            out.append("))")
            out.append(_flood(rng, zalgo_density))
            key_var = new_key_var

        # Unlock the code.
        decrypted_var = n()
        out.append(f"{decrypted_var} = (")
        out.append(_flood(rng, zalgo_density))
        out.append(f"{xor_repeat}(")
        out.append(_flood(rng, zalgo_density))
        out.append(f"{decoded_var},")
        out.append(_flood(rng, zalgo_density))
        out.append(f"{key_var}")
        out.append(_flood(rng, zalgo_density))
        out.append("))")
        out.append(_flood(rng, zalgo_density))

        # Use the unlocked data from here on.
        decoded_var = decrypted_var

    # Uncompress the data.
    decompressed_var = n()
    out.append(f"{decompressed_var} = (")
    out.append(_flood(rng, zalgo_density))
    out.append(f"{zlm}.decompress(")
    out.append(_flood(rng, zalgo_density))
    out.append(f"{decoded_var}")
    out.append(_flood(rng, zalgo_density))
    out.append("))")
    out.append(_flood(rng, zalgo_density))

    # Turn the raw data back into text and run it.
    source_var = n()
    out.append(f"{source_var} = (")
    out.append(_flood(rng, zalgo_density))
    out.append(f"{decompressed_var}.decode('utf-8')")
    out.append(_flood(rng, zalgo_density))
    out.append(")")
    out.append(_flood(rng, zalgo_density))

    out.append("exec(")
    out.append(_flood(rng, zalgo_density))
    out.append(f"{source_var}")
    out.append(_flood(rng, zalgo_density))
    out.append(")")
    out.append(_flood(rng, zalgo_density, 6))

    return "\n".join(out)
