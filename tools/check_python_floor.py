#!/usr/bin/env python3
"""Checks that the code keeps to what Python 3.10 and 3.11 can read: the Fabric runtime and many workstations run those.

Python 3.12 allows three things inside f-strings that 3.10 and 3.11 refuse: a quote of the same kind as the string's
own, a backslash inside the braces, and a comment or a line break inside the braces of a single-line string. This
finds them with the tokenizer of the Python that runs it (3.12 or later). Exit code 1 when it finds any.
"""
from __future__ import annotations

import ast
import io
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def findings(path: Path) -> list:
    source = path.read_text(encoding="utf-8")
    out = []
    try:
        ast.parse(source, feature_version=(3, 10))
    except SyntaxError as error:
        out.append(f"{path.relative_to(ROOT)}:{error.lineno}: not Python 3.10 syntax: {error.msg}")
    if sys.version_info < (3, 12):
        return out
    stack = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.FSTRING_START:
            stack.append({"quote": token.string.lstrip("rRfFbB"), "depth": 0, "line": token.start[0]})
        elif token.type == tokenize.FSTRING_END:
            stack.pop()
        elif stack:
            top = stack[-1]
            if token.type == tokenize.OP and token.string == "{":
                top["depth"] += 1
            elif token.type == tokenize.OP and token.string == "}":
                top["depth"] -= 1
            elif top["depth"] > 0:
                where = f"{path.relative_to(ROOT)}:{token.start[0]}"
                if token.type == tokenize.STRING and token.string.lstrip("rRbBuU")[0] == top["quote"][0]:
                    out.append(f"{where}: a quote of the string's own kind inside an f-string's braces")
                if token.type == tokenize.STRING and "\\" in token.string:
                    out.append(f"{where}: a backslash inside an f-string's braces")
                if token.type in (tokenize.COMMENT, tokenize.NL) and len(top["quote"]) == 1:
                    out.append(f"{where}: a comment or a line break inside the braces of a single-line f-string")
    return out


def main() -> int:
    paths = sorted(ROOT.glob("*.py")) + sorted((ROOT / "scenario_lab").rglob("*.py")) + sorted((ROOT / "tools").rglob("*.py")) + sorted((ROOT / "tests").rglob("*.py"))
    found = [row for path in paths for row in findings(path)]
    for row in found:
        print(row)
    print(f"{len(paths)} files read; {len(found)} places that Python 3.10 or 3.11 would refuse.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
