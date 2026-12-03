#!/usr/bin/env python3
"""Saves the definition that Fabric holds for one item of the current deployment, as files you can read.

    python tools/read_item_definition.py Plan
    python tools/read_item_definition.py DataAgent
    python tools/read_item_definition.py Ontology

It reads; it changes nothing in Fabric. The parts are written under .deploy/<suffix>/definitions/<type>/, which is
not part of the repository. Its first purpose: after you have built the planning sheet of the Plan item by hand
(docs/34-manual-plan.md), this shows what Fabric wrote for it, so that a later version of the runner can create the
sheet unattended from a definition that is known to work. NOT EXECUTED by the author.
"""
from __future__ import annotations

import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import fabric_spec as spec      # noqa: E402
from deployer import cloud, core, names      # noqa: E402

KINDS = {"Plan": (spec.PLAN, "plans"), "DataAgent": (spec.DATA_AGENT, "dataAgents"), "Ontology": (spec.ONTOLOGY, "ontologies"),
         "SemanticModel": (spec.SEMANTIC_MODEL, "semanticModels"), "Report": (spec.REPORT, "reports")}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0] not in KINDS:
        print(__doc__)
        print("Item types: " + ", ".join(KINDS))
        return 2
    kind = argv[0]
    name, collection = KINDS[kind]
    current = ROOT / ".deploy" / "current"
    if not current.exists():
        print("There is no deployment yet: python tools/deploy.py plan --new --capacity NAME")
        return 2
    folder = ROOT / ".deploy" / current.read_text(encoding="utf-8").strip()
    cfg = names.read_env(folder / "demo.env")
    if cfg.get("OFFLINE_REHEARSAL") == "1":
        print("The current deployment is a rehearsal on this computer: there is nothing in Fabric to read.")
        return 2
    redact = core.Redactor()
    try:
        fabric = cloud.Fabric(cloud.Az(redact), cfg.get("FABRIC_API") or names.DEFAULT_API)
        workspace = next((one for one in fabric.listing("workspaces") if one.get("displayName") == cfg["FABRIC_WORKSPACE_NAME"]), None)
        if not workspace:
            print(f"The workspace {cfg['FABRIC_WORKSPACE_NAME']} is not there.")
            return 3
        found = next((one for one in fabric.listing(f"workspaces/{workspace['id']}/items") if one.get("type") == kind and one.get("displayName") == name), None)
        if not found:
            print(f"There is no {kind} named {name} in the workspace.")
            return 3
        status, headers, body = fabric.call("POST", f"workspaces/{workspace['id']}/{collection}/{found['id']}/getDefinition")
        if status == 202:
            location = cloud.api_address(fabric.api, cloud.header(headers, "Location"))
            for _ in range(60):
                state = fabric.get(location) or {}
                if state.get("status") == "Succeeded":
                    body = fabric.get(location.rstrip("/") + "/result")
                    break
                if state.get("status") in ("Failed", "Undefined"):
                    print(redact(f"Fabric says reading the definition failed: {state.get('error')}"))
                    return 1
                import time
                time.sleep(5)
    except core.Blocked as stop:
        print(redact(f"BLOCKED: {stop.detail}\n  > {stop.action}"))
        return 3
    except core.StepFailed as failure:
        print(redact(f"FAILED: {failure}"))
        return 1
    parts = ((body or {}).get("definition") or {}).get("parts") or []
    target = folder / "definitions" / kind
    for part in parts:
        path = target / part["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(part["payload"]))
    print(f"Saved {len(parts)} parts of {kind} {name} under {target.relative_to(ROOT)}/. Nothing in Fabric was changed.")
    for part in parts:
        print("  " + part["path"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
