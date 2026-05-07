# Command-line tool for pyprotect.
# Give it a file and it scrambles that file.
# Give it a folder and it scrambles the whole project.
#
# pyprotect input.py -o out.py
# pyprotect ./src -o ./dist

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

from pyprotect.analysis.project import DEFAULT_WALK_EXCLUDES
from pyprotect.core.project import obfuscate_project
from pyprotect.core.single import obfuscate


def main(argv: list[str] | None = None) -> None:
    """Read the command-line options and run."""
    p = argparse.ArgumentParser(
        prog="pyprotect",
        description=(
            "Multi-stage Python source obfuscator. "
            "Pass a .py file for single-file mode, or a directory for "
            "project-wide mode (cross-module imports are kept consistent)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            examples:
              pyprotect input.py -o out.py
              pyprotect input.py -o out.py --layers 3 --no-junk
              pyprotect ./src -o ./dist
              pyprotect ./src -o ./dist --layers 2 --exclude tests
              pyprotect ./src -o ./dist --seed 1337
        """),
    )

    p.add_argument("input", help="a .py file or project directory")
    p.add_argument("-o", "--output", required=True,
                   help="output file or directory")

    # On/off switches for each scrambling step.
    p.add_argument("--no-strings", action="store_true", help="skip string encoding")
    p.add_argument("--no-rename", action="store_true", help="skip renaming")
    p.add_argument("--no-numbers", action="store_true", help="skip number obfuscation")
    p.add_argument("--no-junk", action="store_true", help="skip junk code")
    p.add_argument("--no-wrap", action="store_true", help="skip wrapping")
    p.add_argument("--encrypt", action="store_true",
                   help="encrypt payload with split-key XOR (key hidden in the file)")
    p.add_argument("--no-zalgo", action="store_true", help="turn off zalgo")
    p.add_argument("--zalgo-density", type=int, default=300,
                   help="marks per character (default: 300)")
    p.add_argument("--layers", type=int, default=1,
                   help="wrap nesting depth")
    p.add_argument("--seed", type=int, default=None,
                   help="RNG seed for reproducible output")

    # Project-only options. Ignored when scrambling a single file.
    p.add_argument("--exclude", action="append", default=[],
                   help="(project) directory to skip")
    p.add_argument("--no-preserve-public", action="store_true",
                   help="(project) also rename __all__ names")
    p.add_argument("--no-copy-others", action="store_true",
                   help="(project) don't copy non-Python files")

    p.add_argument("-v", "--verbose", action="store_true")

    args = p.parse_args(argv)
    src = Path(args.input)
    dst = Path(args.output)

    if not src.exists():
        p.error(f"input not found: {src}")
    if args.layers < 0:
        p.error("--layers must be >= 0")
    if args.zalgo_density < 0:
        p.error("--zalgo-density must be >= 0")

    zalgo = 0 if args.no_zalgo else args.zalgo_density

    if src.is_file():
        _run_single(src, dst, args, zalgo)
    elif src.is_dir():
        _run_project(src, dst, args, zalgo)
    else:
        p.error(f"input is not a file or directory: {src}")


def _run_single(src: Path, dst: Path,
                args: argparse.Namespace, zalgo: int) -> None:
    """Scramble a single file."""
    source = src.read_text(encoding="utf-8")
    if args.verbose:
        print(f"[*] file mode: read {len(source)} bytes from {src}", file=sys.stderr)

    out = obfuscate(
        source,
        do_strings=not args.no_strings,
        do_rename=not args.no_rename,
        do_numbers=not args.no_numbers,
        do_junk=not args.no_junk,
        do_wrap=not args.no_wrap,
        do_encrypt=args.encrypt,
        wrap_layers=args.layers,
        zalgo_density=zalgo,
        seed=args.seed,
    )

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(out, encoding="utf-8")

    if args.verbose:
        ratio = len(out) / max(1, len(source))
        print(f"[*] wrote {len(out)} bytes to {dst} ({ratio:.2f}x)", file=sys.stderr)


def _run_project(src: Path, dst: Path,
                 args: argparse.Namespace, zalgo: int) -> None:
    """Scramble an entire project."""
    src = src.resolve()
    dst = dst.resolve()

    if dst == src or src in dst.parents:
        sys.exit("error: output must not be inside input directory")

    excludes = DEFAULT_WALK_EXCLUDES | set(args.exclude)

    if args.verbose:
        print(f"[*] project mode: walking {src}", file=sys.stderr)

    stats = obfuscate_project(
        src, dst,
        excludes=excludes,
        do_strings=not args.no_strings,
        do_rename=not args.no_rename,
        do_numbers=not args.no_numbers,
        do_junk=not args.no_junk,
        do_wrap=not args.no_wrap,
        do_encrypt=args.encrypt,
        wrap_layers=args.layers,
        zalgo_density=zalgo,
        preserve_public=not args.no_preserve_public,
        seed=args.seed,
        copy_others=not args.no_copy_others,
        verbose=args.verbose,
    )

    ratio = stats["total_out"] / max(1, stats["total_in"])
    print(f"[done] {stats['py_obfuscated']} files obfuscated, "
          f"{stats['py_skipped']} skipped, "
          f"{stats['other_copied']} non-py files copied, "
          f"size {stats['total_in']:,} -> {stats['total_out']:,} "
          f"({ratio:.1f}x)", file=sys.stderr)


if __name__ == "__main__":
    main()
