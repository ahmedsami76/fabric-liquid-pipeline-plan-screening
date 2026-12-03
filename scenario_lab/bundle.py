"""Where the files that travel with the library are, and which build of the library this is.

The calculation modules read three files: the configuration, the file of invented offline observations that the
optional illustration reads, and the expected measures of the shipped configuration. In a checkout of the repository they
are in config/, data/fixtures/ and fabric/. In the installed package (the wheel that tools/build_fabric.py builds for
a Fabric environment) the same three files are inside the package, under scenario_lab/_bundle/, at the same relative
paths. root() answers for both.

digest() is one hash over the modules and those three files. A notebook states the digest it was written for and
refuses to run on any other build of the package, so that what runs is what was rehearsed. The digest is the same
in a checkout and in the installed package, because it is taken over the same names and the same bytes.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

RESOURCES = ("config/lab.json", "data/fixtures/invented_offline_observations.csv", "fabric/expected-measures.json")
INSIDE = "_bundle"
PACKAGE = "scenario_lab"


def _here() -> Path:
    return Path(__file__).resolve().parent


def root() -> Path:
    """The folder that holds config/, data/fixtures/ and fabric/expected-measures.json."""
    inside = _here() / INSIDE
    return inside if inside.is_dir() else _here().parent


def path(relative: str) -> Path:
    return root() / relative


def modules() -> list:
    return sorted(one.name for one in _here().glob("*.py"))


def members() -> list:
    """(name, path) of every file the digest covers, in a fixed order. The names are those of the repository."""
    return [(f"{PACKAGE}/{name}", _here() / name) for name in modules()] + [(name, path(name)) for name in RESOURCES]


def content(where: Path) -> bytes:
    """The bytes that count: line ends as LF, whatever a checkout did to them."""
    return where.read_bytes().replace(b"\r\n", b"\n")


def digest() -> str:
    out = hashlib.sha256()
    for name, where in members():
        out.update(name.encode("utf-8") + b"\0" + content(where) + b"\0")
    return out.hexdigest()
