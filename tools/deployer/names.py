"""Names and settings: one suffix of three characters for a deployment, and the settings file made from it.

The suffix is chosen when a deployment is started and written into that deployment's settings,
.deploy/<suffix>/demo.env. Every later run reads it there, so a plan, its apply and every resume speak of the same
workspace.
"""
from __future__ import annotations

import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import fabric_spec as spec      # noqa: E402

ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
REPOSITORY = spec.REPOSITORY
REPOSITORY_KEY = "DEPLOYMENT_REPOSITORY"
DEFAULT_API = "https://api.fabric.microsoft.com/v1"
ASSIGNMENT = re.compile(r'^(?P<key>[A-Z][A-Z0-9_]*)=(?P<quote>"?)(?P<value>[^"\n]*?)(?P=quote)\s*(#.*)?$')
ORDER = ("DEPLOYMENT_SUFFIX", REPOSITORY_KEY, "OFFLINE_REHEARSAL", "AZURE_SUBSCRIPTION_ID", "FABRIC_CAPACITY_NAME", "FABRIC_CAPACITY_ID",
         "FABRIC_WORKSPACE_NAME", "FABRIC_WORKSPACE_ID", "FABRIC_API")
PLACEHOLDERS = {"PLAN", "DIGEST", "SUFFIX", "STEP", "NAME", "JOB", "ID"}


def new_suffix(choice=secrets.choice) -> str:
    return "".join(choice(ALPHABET) for _ in range(3))


def valid_suffix(suffix: str) -> bool:
    return len(suffix) == 3 and all(char in ALPHABET for char in suffix)


def generated(suffix: str) -> dict:
    return {"DEPLOYMENT_SUFFIX": suffix, REPOSITORY_KEY: REPOSITORY, "FABRIC_WORKSPACE_NAME": f"{spec.WORKSPACE_BASE}-{suffix}", "FABRIC_API": DEFAULT_API}


def read_env(path: Path) -> dict:
    """The assignments of a settings file, read as text. The file is not run."""
    values = {}
    for row in Path(path).read_text(encoding="utf-8").splitlines():
        match = ASSIGNMENT.match(row.strip())
        if match:
            values[match["key"]] = match["value"]
    return values


def write_env(path: Path, values: dict) -> None:
    """Writes the settings of a deployment. No secret is ever among them."""
    rows = ["# Settings of one deployment of the Liquid Pipeline Scenario Lab. Written by tools/deploy.py.",
            "# No token, key or connection string belongs in this file, and the runner writes none."]
    keys = [key for key in ORDER if key in values] + sorted(key for key in values if key not in ORDER)
    rows += [f'{key}="{values[key]}"' for key in keys]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".env.part")
    temporary.write_text("\n".join(rows) + "\n", encoding="utf-8")
    temporary.replace(path)
