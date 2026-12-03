#!/usr/bin/env python3
"""Offline preflight of the Fabric package: checks that fabric/ is whole, consistent and built from this repository.

    python tools/package_check.py

Reaches no network and signs in to nothing. Exit code 0: nothing wrong. 1: problems, listed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

from deployer import package      # noqa: E402


def main() -> int:
    found = package.problems(ROOT)
    for row in found:
        print("problem:", row)
    if found:
        print(f"\n{len(found)} problems. `python tools/build_fabric.py` writes the generated files again.")
        return 1
    print(f"The package is whole: {package.count(ROOT)} generated files match the build, the wheel holds the library of this repository and the notebooks are written for it, "
          f"and the expected measures are those of config/lab.json. Package {package.digest(ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
