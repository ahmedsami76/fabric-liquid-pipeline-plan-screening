#!/usr/bin/env python3
"""The deployment runner of the Liquid Pipeline Scenario Lab:  python tools/deploy.py --help

Standard library only. It talks to Azure through the Azure CLI's sign-in and to Fabric through its REST API, or,
with --offline, to a stand-in workspace on this computer and to no network at all.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deployer.cli import main      # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
