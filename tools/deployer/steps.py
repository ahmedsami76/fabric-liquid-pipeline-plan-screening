"""The steps of a deployment of the Liquid Pipeline Scenario Lab, in order.

Everything is created inside the deployment's own workspace and nowhere else. The steps create and update; none
deletes. Preview features wait for their own opt-in. The optional thermal illustration waits for its own option.
There is no step for an Eventhouse, an eventstream or any source: the event templates under fabric/realtime are not
deployed, and the runner cannot be asked to deploy them.

NOT EXECUTED AGAINST A TENANT by the author. Each call is written against Microsoft's reference or against a call
that the sister demo's runner has made on a real tenant; docs/22-limitations-and-evidence.md says which is which.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets

import fabric_spec as spec

from . import package
from .cloud import CloudError, operation, run_job
from .core import Blocked, Probe, Step, StillRunning, after, blocked, done, todo, unverified

PREFLIGHT, CORE, REPORT, IQ, THERMAL = "Preflight", "Phase 1: core lab", "Phase 2: semantic model and report", "Phase 3: Fabric IQ (preview)", \
    "Phase 4: optional thermal illustration"
THERMAL_NOTEBOOK = "10_thermal_illustration"
CAN_HOLD = re.compile(r"^(F\d+|FT1|P\d+|A\d+|EM\d+|DCT1)$", re.I)
# Regions where Microsoft's documentation says the Plan item is not available (read on 1 December 2026).
TENANT_SETTINGS = {
    "ontology": ["Enable Ontology item (preview)", "Users can create Graph (preview)"],
    "data-agent": ["Users can create and share Data agent item types (preview)", "Users can use Copilot and other features powered by Azure OpenAI",
                   "Data sent to Azure OpenAI can be processed outside your capacity's geographic region (only if your capacity is outside the US and EU)"],
    "plan": ["Users can create Plan (preview) items", "Allow XMLA endpoints and Analyze in Excel with on-premises semantic models", "Embed content in apps"],
}


# --------------------------------------------------------------------------------------------- helpers
def suffix(ctx) -> str:
    return ctx.cfg["DEPLOYMENT_SUFFIX"]


def marker(ctx) -> str:
    return f"deployment {suffix(ctx)}"


def workspace(ctx) -> dict | None:
    def find():
        name = ctx.cfg["FABRIC_WORKSPACE_NAME"]
        return next((one for one in ctx.fabric.listing("workspaces") if one.get("displayName") == name), None)
    return ctx.remember("workspace", find)


def ws(ctx) -> str:
    found = workspace(ctx)
    if not found:
        raise Blocked("The deployment's workspace is not there.", "Run the same apply again: the workspace step comes first.")
    return found["id"]


def items(ctx) -> list:
    return ctx.remember("items", lambda: ctx.fabric.listing(f"workspaces/{ws(ctx)}/items"))


def item(ctx, kind: str, name: str) -> dict | None:
    return next((one for one in items(ctx) if one.get("type") == kind and one.get("displayName") == name), None)


def need_item(ctx, kind: str, name: str) -> dict:
    found = item(ctx, kind, name)
    if not found:
        raise CloudError(f"The {kind} {name} is not in the workspace, and this step needs it.")
    return found


def inside(probe):
    """A probe for something in the workspace: while the workspace is not there, the step simply comes later."""
    def wrapped(ctx) -> Probe:
        if not workspace(ctx):
            return after("p1.workspace")
        return probe(ctx)
    return wrapped


def part(path: str, text: str) -> dict:
    return {"path": path, "payload": base64.b64encode(text.encode("utf-8")).decode("ascii"), "payloadType": "InlineBase64"}


def filled(text: str, values: dict, where: str) -> str:
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    left = re.findall(r"\{\{[A-Z_:0-9a-z]+\}\}", text)
    if left:
        raise CloudError(f"{where} still holds {sorted(set(left))} after the workspace's values were filled in. Build the package again.")
    return text


def package_digest(ctx) -> str:
    return ctx.remember("package-digest", lambda: package.digest(ctx.root))


def stamped(ctx, step_id: str, key: str = "package") -> bool:
    """Whether the step last completed with the package as it is now."""
    return ctx.state.step(step_id).get("evidence", {}).get(key) == package_digest(ctx)


def stamp(ctx, **more) -> None:
    ctx.state.settle(ctx.current, "-", package=package_digest(ctx), **more)


def lakehouse(ctx) -> dict:
    return need_item(ctx, "Lakehouse", spec.LAKEHOUSE)


def sql_endpoint(ctx) -> dict:
    details = ctx.remember("lakehouse-details", lambda: ctx.fabric.get(f"workspaces/{ws(ctx)}/lakehouses/{lakehouse(ctx)['id']}")) or {}
    return (details.get("properties") or {}).get("sqlEndpointProperties") or {}


def create_or_update(ctx, kind: str, collection: str, name: str, parts: list, description: str = "", fmt: str = "") -> None:
    """Creates an item with its definition, or writes the definition again on the item of this deployment's workspace."""
    definition = {"parts": parts, **({"format": fmt} if fmt else {})}
    existing = item(ctx, kind, name)
    if existing:
        ctx.say(f"      {name} is there: writing its definition again")
        operation(ctx, f"{collection}-definition", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/{collection}/{existing['id']}/updateDefinition",
                                                                           {"definition": definition}))
    else:
        operation(ctx, collection, lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/{collection}",
                                                           {"displayName": name, **({"description": description} if description else {}), "definition": definition}))


# ------------------------------------------------------------------------------------------- preflight
def probe_package(ctx) -> Probe:
    problems = package.problems(ctx.root)
    if problems:
        return blocked(f"{len(problems)} problems in the package: " + "; ".join(problems[:4]) + ("; ..." if len(problems) > 4 else ""),
                       "python tools/package_check.py     (lists them all)\npython tools/build_fabric.py      (writes the generated files again)")
    return done(f"{package.count(ctx.root)} generated files match the build; the expected measures are those of config/lab.json")


def probe_signin(ctx) -> Probe:
    account = ctx.remember("account", ctx.az.account)
    user, tenant = (account.get("user") or {}).get("name", ""), account.get("tenantId", "")
    target = ctx.state.target
    if target.get("tenant_id") and target["tenant_id"] != tenant:
        return blocked(f"This deployment was started in tenant {target['tenant_id']}, and the Azure CLI is now signed in to {tenant}.",
                       f"az login --tenant {target['tenant_id']}\nThen run this again. A deployment stays in the tenant it was started in.")
    if not target.get("tenant_id"):
        ctx.state.set_target(user=user, tenant_id=tenant)
    return done(f"signed in as {user}, tenant {tenant}")


def capacities(ctx) -> list:
    return ctx.remember("capacities", lambda: ctx.fabric.listing("capacities"))


def chosen_capacity(ctx) -> dict | None:
    wanted_id, wanted_name = ctx.cfg.get("FABRIC_CAPACITY_ID", ""), ctx.cfg.get("FABRIC_CAPACITY_NAME", "")
    return next((one for one in capacities(ctx) if (wanted_id and one.get("id") == wanted_id) or (wanted_name and one.get("displayName") == wanted_name)), None)


def probe_capacity(ctx) -> Probe:
    usable = [one for one in capacities(ctx) if one.get("state") == "Active" and CAN_HOLD.match(one.get("sku", ""))]
    listed = "; ".join(f"{one.get('displayName')} ({one.get('sku')}, {one.get('region')})" for one in usable) or "none"
    if not (ctx.cfg.get("FABRIC_CAPACITY_ID") or ctx.cfg.get("FABRIC_CAPACITY_NAME")):
        return blocked("No capacity has been chosen for this deployment.",
                       f"python tools/deploy.py plan --capacity NAME\nCapacities you can use: {listed}\nThe runner never creates, resizes or pauses a capacity.")
    capacity = chosen_capacity(ctx)
    if not capacity:
        return blocked(f"The capacity {ctx.cfg.get('FABRIC_CAPACITY_NAME') or ctx.cfg.get('FABRIC_CAPACITY_ID')} is not among the capacities you can see.",
                       f"Capacities you can use: {listed}\npython tools/deploy.py plan --capacity NAME")
    if capacity.get("state") != "Active":
        return blocked(f"The capacity {capacity.get('displayName')} is {capacity.get('state')}.", "Resume it in the Azure portal, or choose another, then run this again.")
    if not CAN_HOLD.match(capacity.get("sku", "")):
        return blocked(f"The capacity {capacity.get('displayName')} is of SKU {capacity.get('sku')}, which cannot hold Fabric items.", f"Capacities you can use: {listed}")
    return done(f"{capacity.get('displayName')}: {capacity.get('sku')}, {capacity.get('region')}, Active", capacity_id=capacity.get("id"), region=capacity.get("region", ""))


# ------------------------------------------------------------------------------------------ phase 1
def probe_workspace(ctx) -> Probe:
    found = workspace(ctx)
    if not found:
        return todo()
    details = ctx.remember("workspace-details", lambda: ctx.fabric.get(f"workspaces/{found['id']}")) or {}
    if marker(ctx) not in (details.get("description") or ""):
        return blocked(f"A workspace named {found['displayName']} exists that this deployment did not make.",
                       "Start another deployment (python tools/deploy.py plan --new), or rename that workspace. The runner writes only into a workspace it made.")
    return done(f"{found['displayName']} ({found['id']})", workspace_id=found["id"])


def act_workspace(ctx) -> None:
    capacity = chosen_capacity(ctx)
    body = {"displayName": ctx.cfg["FABRIC_WORKSPACE_NAME"], "capacityId": capacity["id"],
            "description": f"Liquid Pipeline Scenario Lab, {marker(ctx)}. Synthetic data only. Made by tools/deploy.py of {spec.REPOSITORY}."}
    try:
        operation(ctx, "workspace", lambda: ctx.fabric.call("POST", "workspaces", body))
    except CloudError as error:
        if error.status in (401, 403) or "capacity" in f"{error} {error.code}".lower():
            raise Blocked(f"Fabric did not let you create the workspace on capacity {capacity.get('displayName')}: {error}",
                          "Creating a workspace needs the tenant's permission to create workspaces and the contributor role on the capacity. "
                          "An administrator of the capacity grants that in the Fabric admin portal. Then run apply again.") from None
        raise


def probe_lakehouse(ctx) -> Probe:
    found = item(ctx, "Lakehouse", spec.LAKEHOUSE)
    return done(f"{spec.LAKEHOUSE} ({found['id']})") if found else todo()


def act_lakehouse(ctx) -> None:
    operation(ctx, "lakehouse", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/lakehouses", {
        "displayName": spec.LAKEHOUSE, "description": "Tables of the Liquid Pipeline Scenario Lab. Synthetic data only."}))


# ---------------------------------------------------------------------------- the environment
PUBLISHING = ("Running", "Waiting")


def environment_about(ctx) -> dict:
    return ctx.remember("environment-about", lambda: json.loads((ctx.root / "fabric" / "environment" / "environment.json").read_text(encoding="utf-8")))


def environment_item(ctx) -> dict | None:
    return item(ctx, "Environment", spec.ENVIRONMENT)


def publish_state(ctx, found: dict) -> str:
    details = ctx.fabric.get(f"workspaces/{ws(ctx)}/environments/{found['id']}") or {}
    return ((details.get("properties") or {}).get("publishDetails") or {}).get("state") or ""


def published_wheels(ctx, found: dict) -> list:
    """The lab's wheels among the published libraries of the environment. The answer's shape has changed between versions
    of the API, so the names are looked for wherever they are."""
    try:
        listed = ctx.fabric.get(f"workspaces/{ws(ctx)}/environments/{found['id']}/libraries?beta=false")
    except CloudError as error:
        if error.status == 404:              # Fabric answers 404 while nothing has been published
            return []
        raise
    return sorted(set(re.findall(r"scenario_lab-[0-9][0-9A-Za-z._-]*\.whl", json.dumps(listed or {}))))


def environment_ready(ctx) -> bool:
    found = environment_item(ctx)
    return bool(found) and publish_state(ctx, found) == "Success" and published_wheels(ctx, found) == [environment_about(ctx)["wheel"]]


def probe_environment(ctx) -> Probe:
    found = environment_item(ctx)
    if not found:
        return todo()
    wheel, state, held = environment_about(ctx)["wheel"], publish_state(ctx, found), published_wheels(ctx, found)
    if state in PUBLISHING:
        return todo(f"Fabric is publishing the environment: {state}")
    others = [name for name in held if name != wheel]
    if others:
        return blocked(f"The environment {spec.ENVIRONMENT} holds {', '.join(others)}, a build of the library that is not this package's.",
                       f"The runner removes nothing. In the workspace, open {spec.ENVIRONMENT}, Custom libraries, remove that file and publish; then run apply again.\n"
                       "Or start another deployment in its own workspace:   python tools/deploy.py plan --new")
    if state == "Success" and held == [wheel] and stamped(ctx, "p1.environment"):
        return done(f"{spec.ENVIRONMENT} ({found['id']}): {wheel} is published")
    return todo("the environment does not hold the library of the package as it is now" if held else f"nothing of the lab is published in it (publish state: {state or 'none'})")


def act_environment(ctx) -> None:
    about = environment_about(ctx)
    wheel = about["wheel"]
    raw = (ctx.root / "fabric" / "environment" / wheel).read_bytes()
    if hashlib.sha256(raw).hexdigest() != about["sha256"]:
        raise Blocked(f"fabric/environment/{wheel} is not the file that environment.json names.", "python tools/build_fabric.py\nThen run apply again.")
    found = environment_item(ctx)
    if not found:
        operation(ctx, "environment", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/environments", {
            "displayName": spec.ENVIRONMENT, "description": about["description"]}))
        ctx.cache.pop("items", None)
        found = environment_item(ctx)
        if not found:
            raise StillRunning("Fabric accepted the environment and does not list it yet.")
    base = f"workspaces/{ws(ctx)}/environments/{found['id']}"
    journalled = bool(ctx.state.pending(ctx.current).get("environment-publish"))
    if not journalled and publish_state(ctx, found) not in PUBLISHING:       # a publish under way is waited for, never doubled
        ctx.say(f"      sending {wheel} ({len(raw):,} bytes) to the environment's staging, then publishing")
        ctx.fabric.call("POST", f"{base}/staging/libraries/{wheel}", raw=raw)
    if journalled or publish_state(ctx, found) not in PUBLISHING:
        operation(ctx, "environment-publish", lambda: ctx.fabric.call("POST", f"{base}/staging/publish?beta=false"))
    deadline = ctx.clock() + ctx.options.limits["environment"]
    while True:
        state = publish_state(ctx, found)
        if state == "Success":
            break
        if state not in PUBLISHING:
            raise CloudError(f"Fabric says the publish of {spec.ENVIRONMENT} ended as {state or 'unknown'}. Open the environment in the workspace: it shows why.")
        if ctx.clock() >= deadline:
            raise StillRunning(f"The environment is still publishing ({state}) after {ctx.options.limits['environment']} seconds.")
        ctx.sleep(ctx.options.limits["poll"])
    held = published_wheels(ctx, found)
    if held != [wheel]:
        raise Blocked(f"The environment published, and its libraries are {held or 'none'}, not {wheel} alone.",
                      f"Open {spec.ENVIRONMENT} in the workspace, Custom libraries: it should hold {wheel} and no other scenario_lab file. "
                      "docs/30-manual-core.md has the steps by hand. Then run apply again.")
    stamp(ctx, wheel=wheel, wheel_sha256=about["sha256"], library_digest=about["library_digest"], environment_id=found["id"])


def notebooks_of(phase: str) -> list:
    return [name for name, entry in spec.NOTEBOOKS.items() if entry["phase"] == phase]


def probe_notebooks(phase: str, step_id: str):
    def probe(ctx) -> Probe:
        if not item(ctx, "Lakehouse", spec.LAKEHOUSE):
            return after("p1.lakehouse")
        if not environment_ready(ctx):
            return after("p1.environment")
        missing = [name for name in notebooks_of(phase) if not item(ctx, "Notebook", name)]
        if missing:
            return todo("not in the workspace: " + ", ".join(missing))
        if not stamped(ctx, step_id):
            return todo("the notebooks in the workspace were not imported from the package as it is now")
        return done(f"{len(notebooks_of(phase))} notebooks, each bound to {spec.LAKEHOUSE} and attached to {spec.ENVIRONMENT}")
    return inside(probe)


def act_notebooks(phase: str):
    def act(ctx) -> None:
        house, attached = lakehouse(ctx), need_item(ctx, "Environment", spec.ENVIRONMENT)
        for name in notebooks_of(phase):
            document = json.loads((ctx.root / "fabric" / "notebooks" / f"{name}.ipynb").read_text(encoding="utf-8"))
            document["metadata"]["dependencies"] = {"lakehouse": {"default_lakehouse": house["id"], "default_lakehouse_name": spec.LAKEHOUSE,
                                                                  "default_lakehouse_workspace_id": ws(ctx)},
                                                    "environment": {"environmentId": attached["id"], "workspaceId": ws(ctx)}}
            create_or_update(ctx, "Notebook", "notebooks", name, [part("notebook-content.ipynb", json.dumps(document))], fmt="ipynb")
            ctx.cache.pop("items", None)
        stamp(ctx)
    return act


def probe_pipeline(name: str, step_id: str, prerequisite: str):
    def probe(ctx) -> Probe:
        if any(not item(ctx, "Notebook", notebook) for _, notebook, _ in spec.PIPELINES[name]["activities"]):
            return after(prerequisite)
        if not item(ctx, "DataPipeline", name):
            return todo()
        if not stamped(ctx, step_id):
            return todo("the pipeline in the workspace was not made from the package as it is now")
        return done(f"{name}: {len(spec.PIPELINES[name]['activities'])} notebook activities, one after the other")
    return inside(probe)


def act_pipeline(name: str):
    def act(ctx) -> None:
        values = {"WORKSPACE_ID": ws(ctx), **{f"NOTEBOOK:{notebook}": need_item(ctx, "Notebook", notebook)["id"] for _, notebook, _ in spec.PIPELINES[name]["activities"]}}
        content = filled((ctx.root / "fabric" / "pipelines" / f"{name}.json").read_text(encoding="utf-8"), values, f"fabric/pipelines/{name}.json")
        create_or_update(ctx, "DataPipeline", "dataPipelines", name, [part("pipeline-content.json", content)], spec.PIPELINES[name]["description"])
        stamp(ctx)
    return act


def probe_batch_run(ctx) -> Probe:
    if not item(ctx, "DataPipeline", spec.BATCH_PIPELINE):
        return after("p1.pipeline")
    saved = ctx.state.step("p1.run").get("evidence", {})
    run = saved.get(f"job:{spec.BATCH_PIPELINE}")
    if run and stamped(ctx, "p1.run"):
        return done(f"ran from {run.get('started')} to {run.get('ended')} (job {run.get('id')})")
    return todo("the pipeline has not run with the package as it is now" if run else "")


def act_batch_run(ctx) -> None:
    run_job(ctx, ws(ctx), need_item(ctx, "DataPipeline", spec.BATCH_PIPELINE)["id"], spec.BATCH_PIPELINE, "Pipeline")
    stamp(ctx)


def read_gate(ctx, label: str, pattern: str = spec.GATE_FILE) -> dict | None:
    try:
        raw = ctx.onelake.read(ws(ctx), lakehouse(ctx)["id"], pattern.format(label=label))
        found = json.loads(raw) if raw else None
    except Exception:   # noqa: BLE001  an unreadable result is no result
        return None
    return found if isinstance(found, dict) and found.get("label") == label else None


def probe_gate(ctx) -> Probe:
    if not item(ctx, "Notebook", "90_verify_install"):
        return after("p1.notebooks")
    saved = ctx.state.step("p1.gate").get("evidence", {})
    gate = saved.get("gate") or {}
    if gate.get("passed") and stamped(ctx, "p1.gate") and saved.get("after_run") == (ctx.state.step("p1.run").get("evidence", {}).get(f"job:{spec.BATCH_PIPELINE}") or {}).get("id"):
        return done(f"notebook 90 passed on {gate.get('written_utc')}: {gate.get('tables')} tables read, measures match the expected ones"
                    + (f"; MLflow mirror: {gate.get('mlflow_mirror')}" if gate.get("mlflow_mirror") else ""))
    return todo()


def act_gate(ctx) -> None:
    label = f"core-{secrets.token_hex(4)}"
    notebook = need_item(ctx, "Notebook", "90_verify_install")
    failure = None
    try:
        run_job(ctx, ws(ctx), notebook["id"], "90_verify_install", "RunNotebook", {"deployment_label": {"value": label, "type": "string"}})
    except CloudError as error:
        failure = error
    found = read_gate(ctx, label)
    if not found:
        raise Blocked(f"The verification notebook {'did not pass: ' + str(failure) if failure else 'ran'}, and its result file was not found "
                      f"({spec.GATE_FILE.format(label=label)} in the Lakehouse).",
                      "Open the notebook 90_verify_install in the workspace, Recent runs, the last run: the cell that failed says why. Then run apply again.")
    if not found.get("passed"):
        said = "; ".join(found.get("failed_checks", []) + found.get("differences", [])[:6]) or "no detail"
        raise Blocked(f"Verification did not pass. Notebook 90 found: {said}" + (f" ({found.get('difference_count')} differences in all)" if found.get("difference_count", 0) > 6 else ""),
                      "The tables in the Lakehouse are not what the shipped configuration gives. If you changed the configuration, that is expected: "
                      "the expected measures apply to the shipped one only. Otherwise run the pipeline again (--resubmit p1.run) and then apply again.")
    if not found.get("expected_measures_apply"):
        ctx.say("      note: the configuration is not the shipped one, so only the run's own checks were verified")
    batch = (ctx.state.step("p1.run").get("evidence", {}).get(f"job:{spec.BATCH_PIPELINE}") or {}).get("id")
    if found.get("mlflow_mirror") and found.get("mlflow_mirror") != "recorded":
        ctx.say(f"      note: the MLflow mirror of the training says: {found.get('mlflow_mirror')}. The batch does not depend on it; "
                f"{spec.MIRROR_FILE} in the Lakehouse Files says why")
    stamp(ctx, after_run=batch, gate={"passed": True, "label": label, "written_utc": found.get("written_utc"), "tables": len(found.get("tables", {})),
                                      "versions": found.get("versions", {}), "library_digest": found.get("library_digest", ""),
                                      "mlflow_mirror": found.get("mlflow_mirror", "")})


# ------------------------------------------------------------------------------------------ phase 2
def probe_sql_endpoint(ctx) -> Probe:
    if not item(ctx, "Lakehouse", spec.LAKEHOUSE):
        return after("p1.lakehouse")
    endpoint = sql_endpoint(ctx)
    status = endpoint.get("provisioningStatus")
    if status == "Success" and endpoint.get("connectionString") and endpoint.get("id"):
        return done("the SQL analytics endpoint of the Lakehouse is ready")
    if status == "Failed":
        return blocked("Fabric says the SQL analytics endpoint of the Lakehouse failed to provision.", "Open the Lakehouse in the portal and look at its SQL analytics endpoint.")
    return todo(f"provisioning: {status or 'not started'}")


def act_sql_endpoint(ctx) -> None:
    deadline = ctx.clock() + ctx.options.limits["sql_endpoint"]
    while True:
        ctx.cache.pop("lakehouse-details", None)
        if probe_sql_endpoint(ctx).state == "done":
            return
        if ctx.clock() >= deadline:
            raise StillRunning(f"The SQL analytics endpoint is not ready after {ctx.options.limits['sql_endpoint']} seconds.")
        ctx.sleep(ctx.options.limits["poll"])


def batch_job(ctx) -> str:
    return (ctx.state.step("p1.run").get("evidence", {}).get(f"job:{spec.BATCH_PIPELINE}") or {}).get("id") or ""


def probe_sql_sync(ctx) -> Probe:
    if not item(ctx, "Lakehouse", spec.LAKEHOUSE) or sql_endpoint(ctx).get("provisioningStatus") != "Success":
        return after("p2.sql-endpoint")
    if ctx.state.step("p1.gate").get("status") != "complete":
        return after("p1.gate")
    saved = ctx.state.step("p2.sql-sync").get("evidence", {})
    if saved.get("tables") and saved.get("after_run") == batch_job(ctx):
        return done(f"the endpoint lists the {saved['tables']} tables the semantic model reads, synced after the batch ran")
    return todo("the endpoint has not been asked to sync since the batch ran" if saved.get("tables") else "")


def act_sql_sync(ctx) -> None:
    """Asks the SQL analytics endpoint to sync its metadata now, and checks its answer table by table. Without this the
    endpoint catches up by itself, some time after the notebooks wrote the tables, and a model made before then is empty."""
    endpoint = sql_endpoint(ctx)
    try:
        answer = operation(ctx, "sql-sync", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/sqlEndpoints/{endpoint['id']}/refreshMetadata", {}))
    except CloudError as error:
        if error.status in (400, 401, 403, 404):
            raise Blocked(f"Fabric did not take the request to sync the SQL analytics endpoint: {error}",
                          f"By hand: open the SQL analytics endpoint of {spec.LAKEHOUSE} in the workspace and choose Refresh; wait until the lab's tables are listed.\n"
                          "Then:   --confirm p2.sql-sync") from None
        raise
    rows = answer.get("value", []) if isinstance(answer, dict) else answer or []
    if not rows:
        raise StillRunning("Fabric took the request to sync the SQL analytics endpoint and gave no table list yet.")
    listed = {str(row.get("tableName", "")).rsplit(".", 1)[-1]: row for row in rows}
    failed = [f"{name}: {(row.get('error') or {}).get('errorCode', '')} {(row.get('error') or {}).get('message', '')}".strip()
              for name, row in sorted(listed.items()) if name in spec.MODEL_TABLES and row.get("status") == "Failure"]
    if failed:
        raise Blocked(f"The SQL analytics endpoint could not sync {len(failed)} tables: " + "; ".join(failed[:4]),
                      "Open the SQL analytics endpoint in the workspace; it shows the same errors. When they are gone, run apply again.")
    missing = sorted(name for name in spec.MODEL_TABLES
                     if name not in listed or not (listed[name].get("status") == "Success" or listed[name].get("lastSuccessfulSyncDateTime")))
    if missing:
        raise StillRunning(f"The SQL analytics endpoint does not list {len(missing)} of the {len(spec.MODEL_TABLES)} tables yet: {', '.join(missing[:6])}"
                           + (", ..." if len(missing) > 6 else ""))
    stamp(ctx, after_run=batch_job(ctx), tables=len(spec.MODEL_TABLES), listed=len(listed))


def model_parts(ctx) -> list:
    endpoint = sql_endpoint(ctx)
    base = ctx.root / "fabric" / "powerbi" / "ScenarioLab.SemanticModel"
    values = {"SQL_ENDPOINT": endpoint["connectionString"], "SQL_DATABASE": endpoint["id"]}
    paths = [base / "definition.pbism"] + sorted((base / "definition").rglob("*.tmdl"))
    return [part(path.relative_to(base).as_posix(), filled(path.read_text(encoding="utf-8"), values, path.name)) for path in paths]


def probe_model(ctx) -> Probe:
    if not item(ctx, "Lakehouse", spec.LAKEHOUSE) or sql_endpoint(ctx).get("provisioningStatus") != "Success":
        return after("p2.sql-endpoint")
    if ctx.state.step("p1.gate").get("status") != "complete":
        return after("p1.gate")
    if ctx.state.step("p2.sql-sync").get("status") != "complete":
        return after("p2.sql-sync")
    found = item(ctx, "SemanticModel", spec.SEMANTIC_MODEL)
    if not found:
        return todo()
    return done(f"{spec.SEMANTIC_MODEL} ({found['id']}), Direct Lake on {spec.LAKEHOUSE}") if stamped(ctx, "p2.semantic-model") else \
        todo("the semantic model in the workspace was not made from the package as it is now")


def act_model(ctx) -> None:
    create_or_update(ctx, "SemanticModel", "semanticModels", spec.SEMANTIC_MODEL, model_parts(ctx),
                     "Liquid Pipeline Scenario Lab: studies, candidate plans, status, modeled cost, margins and evidence. Synthetic.", fmt="TMDL")
    stamp(ctx)


def probe_model_refresh(ctx) -> Probe:
    found = item(ctx, "SemanticModel", spec.SEMANTIC_MODEL)
    if not found or ctx.state.step("p2.semantic-model").get("status") != "complete":
        return after("p2.semantic-model")
    saved = ctx.state.step("p2.model-refresh").get("evidence", {})
    if saved.get("status") == "Completed" and saved.get("model_id") == found["id"] and stamped(ctx, "p2.model-refresh") \
            and saved.get("after_run") == batch_job(ctx):
        return done(f"refreshed once, completed {saved.get('ended') or ''}".strip())
    return todo()


def act_model_refresh(ctx) -> None:
    """One refresh of the semantic model after it is made. For a Direct Lake model this reads no data into the model: it
    points the model at the tables as they are now. A model that was never refreshed can show empty visuals."""
    model = need_item(ctx, "SemanticModel", spec.SEMANTIC_MODEL)
    by_hand = (f"By hand: in the workspace, the semantic model {spec.SEMANTIC_MODEL}, Refresh now; wait until its refresh history says Completed.\n"
               "Then:   --confirm p2.model-refresh")
    pending = ctx.state.pending(ctx.current).get("refresh")
    try:
        if not pending:
            before = ctx.powerbi.latest(ws(ctx), model["id"])
            if before.get("status") == "Unknown":            # a refresh is under way that this step did not ask for: it is waited for
                pending = {"before": "", "at": ctx.state.stamp()}
            else:
                pending = {"before": before.get("requestId") or "none", "at": ctx.state.stamp()}
                ctx.state.set_pending(ctx.current, "refresh", pending)
                ctx.powerbi.refresh(ws(ctx), model["id"])
            ctx.state.set_pending(ctx.current, "refresh", pending)
        deadline = ctx.clock() + ctx.options.limits["refresh"]
        while True:
            latest = ctx.powerbi.latest(ws(ctx), model["id"])
            if latest and latest.get("requestId") != pending["before"] and latest.get("status") != "Unknown":
                break
            if ctx.clock() >= deadline:
                raise StillRunning(f"The refresh of {spec.SEMANTIC_MODEL} has not ended after {ctx.options.limits['refresh']} seconds.")
            ctx.sleep(ctx.options.limits["poll"])
    except CloudError as error:
        if error.status in (400, 401, 403, 404):
            ctx.state.clear_pending(ctx.current, "refresh")
            raise Blocked(f"The semantic model could not be refreshed from here: {error}", by_hand) from None
        raise
    ctx.state.clear_pending(ctx.current, "refresh")
    if latest.get("status") != "Completed":
        raise Blocked(ctx.redact(f"The refresh of {spec.SEMANTIC_MODEL} ended as {latest.get('status')}: {str(latest.get('serviceExceptionJson') or '')[:400]}"),
                      f"Open the semantic model in the workspace, Refresh history: it shows the same message. docs/31-manual-semantic-model-and-report.md.\n{by_hand}")
    stamp(ctx, status="Completed", model_id=model["id"], ended=latest.get("endTime") or "", request=latest.get("requestId") or "", after_run=batch_job(ctx))


def probe_report(ctx) -> Probe:
    if not item(ctx, "SemanticModel", spec.SEMANTIC_MODEL):
        return after("p2.semantic-model")
    if ctx.state.step("p2.model-refresh").get("status") != "complete":
        return after("p2.model-refresh")
    found = item(ctx, "Report", spec.REPORT)
    if not found:
        return todo()
    return done(f"{spec.REPORT} ({found['id']}), {len(spec.REPORT_PAGES)} pages") if stamped(ctx, "p2.report") else \
        todo("the report in the workspace was not made from the package as it is now")


def act_report(ctx) -> None:
    base = ctx.root / "fabric" / "powerbi" / "ScenarioLab.Report"
    model = need_item(ctx, "SemanticModel", spec.SEMANTIC_MODEL)
    binding = filled((base / "definition-fabric.pbir.template").read_text(encoding="utf-8"), {"SEMANTIC_MODEL_ID": model["id"]}, "definition.pbir")
    parts = [part("definition.pbir", binding)] + [part(path.relative_to(base).as_posix(), path.read_text(encoding="utf-8"))
                                                   for path in sorted((base / "definition").rglob("*.json"))]
    create_or_update(ctx, "Report", "reports", spec.REPORT, parts,
                     "Liquid Pipeline Scenario Lab: decision, scorecards, cost, engineering evidence, model, timing and checks. Synthetic.")
    stamp(ctx)


def probe_look(ctx) -> Probe:
    return todo() if item(ctx, "Report", spec.REPORT) else after("p2.report")


# ------------------------------------------------------------------------------------------ phase 3
def tenant_settings_text(ctx) -> str:
    wanted = [name for name in ("ontology", "data-agent", "plan") if f"preview:{name}" in ctx.options.granted]
    rows = ["The runner does not read or change tenant settings. In the Fabric admin portal, Tenant settings, a Fabric administrator turns on,",
            "for you or for a security group you are in:"]
    for name in wanted:
        rows += [f"  for {name}:"] + [f"    - {setting}" for setting in TENANT_SETTINGS[name]]
    rows.append("A setting can take some minutes to apply. docs/32 to 34 say what each one is for.")
    return "\n".join(rows)


def probe_tenant(ctx) -> Probe:
    return todo()


def probe_ontology(ctx) -> Probe:
    if ctx.state.step("p1.gate").get("status") != "complete":
        return after("p1.gate")
    if not item(ctx, "Lakehouse", spec.LAKEHOUSE) or sql_endpoint(ctx).get("provisioningStatus") != "Success":
        return after("p2.sql-endpoint")
    found = item(ctx, "Ontology", spec.ONTOLOGY)
    if not found:
        return todo()
    return done(f"{spec.ONTOLOGY} ({found['id']}): {len(spec.ONTOLOGY_ENTITIES)} entity types, {len(spec.ONTOLOGY_ENTITY_RELATIONSHIPS)} relationships, "
                f"bound to {spec.LAKEHOUSE}") if stamped(ctx, "p3.ontology") else todo("the ontology is there and its definition has not been written from this package")


def act_ontology(ctx) -> None:
    base = ctx.root / "fabric" / "ontology" / "definition"
    values = {"WORKSPACE_ID": ws(ctx), "LAKEHOUSE_ID": lakehouse(ctx)["id"], "SQL_ENDPOINT": sql_endpoint(ctx)["connectionString"]}
    parts = [part(path.relative_to(base).as_posix(), filled(path.read_text(encoding="utf-8"), values, path.name)) for path in sorted(base.rglob("*.tmdl"))]
    found = item(ctx, "Ontology", spec.ONTOLOGY)
    if not found:
        # An empty ontology first: Fabric creates it in the current, TMDL-based experience. Then its definition.
        operation(ctx, "ontology", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/ontologies", {
            "displayName": spec.ONTOLOGY, "description": "Line, directed segments, plans, studies, screening and evidence of the Liquid Pipeline Scenario Lab. Synthetic."}))
        for _ in range(12):
            ctx.cache.pop("items", None)
            found = item(ctx, "Ontology", spec.ONTOLOGY)
            if found:
                break
            ctx.sleep(ctx.options.limits["poll"])
        if not found:
            raise StillRunning("Fabric accepted the ontology and does not list it yet.")
    operation(ctx, "ontology-definition", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/ontologies/{found['id']}/updateDefinition?updateMetadata=false",
                                                                  {"definition": {"parts": parts}}))
    stamp(ctx)


def agent_url(ctx, agent: dict) -> str:
    return f"workspaces/{ws(ctx)}/dataAgents/{agent['id']}"


def probe_agent(ctx) -> Probe:
    if not item(ctx, "SemanticModel", spec.SEMANTIC_MODEL):
        return after("p2.semantic-model")
    found = item(ctx, "DataAgent", spec.DATA_AGENT)
    if not found:
        return todo()
    if not stamped(ctx, "p3.data-agent"):
        return todo("the data agent is there and has not been configured and published from this package")
    with_ontology = ctx.state.step("p3.data-agent").get("evidence", {}).get("ontology")
    return done(f"{spec.DATA_AGENT} ({found['id']}), published, read-only; grounded on the semantic model" + (" and the ontology" if with_ontology else " only"))


def act_agent(ctx) -> None:
    model = need_item(ctx, "SemanticModel", spec.SEMANTIC_MODEL)
    agent = item(ctx, "DataAgent", spec.DATA_AGENT)
    if not agent:
        operation(ctx, "data-agent", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/dataAgents", {"displayName": spec.DATA_AGENT}))
        ctx.cache.pop("items", None)
        agent = need_item(ctx, "DataAgent", spec.DATA_AGENT)
    url = agent_url(ctx, agent)
    ctx.fabric.call("PATCH", f"{url}/staging/settings", {"aiInstructions": (ctx.root / "fabric" / "data-agent" / "instructions.md").read_text(encoding="utf-8")})

    def source():
        return next((one for one in ctx.fabric.listing(f"{url}/staging/datasources") if (one.get("itemReference") or {}).get("itemId") == model["id"]), None)

    datasource = source()
    if not datasource:
        ctx.fabric.call("POST", f"{url}/staging/datasources", {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": model["id"], "workspaceId": ws(ctx)}})
        datasource = source()
    if not datasource:
        raise CloudError("The semantic model was added to the data agent and is not among its data sources.")
    elements = f"{url}/staging/datasources/{datasource['id']}/elements"
    tables = {one.get("displayName"): one for one in ctx.fabric.listing(elements) if one.get("type") == "Table"}
    missing = [name for name in spec.AGENT_TABLES if name not in tables]
    if missing:
        raise CloudError(f"The data agent does not see these tables of the semantic model: {', '.join(missing)}.")
    for name in spec.AGENT_TABLES:
        if not tables[name].get("isSelected"):
            ctx.fabric.call("PATCH", f"{elements}?id={tables[name]['id']}", {"isSelected": True})
    ontology = item(ctx, "Ontology", spec.ONTOLOGY)
    if ontology:
        # Through the agent's definition: the datasources call does not take an ontology.
        current = operation(ctx, "agent-definition-read", lambda: ctx.fabric.call("POST", f"{url}/getDefinition")) or {}
        prefix = "Files/Config/draft/ontologies/"
        kept = [one for one in (current.get("definition") or {}).get("parts", []) if not one.get("path", "").startswith(prefix)]
        config = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/dataAgent/definition/ontology/1.0.0/schema.json",
                  "artifactId": ontology["id"], "workspaceId": ws(ctx), "displayName": spec.ONTOLOGY,
                  "elements": [{"id": name, "is_selected": True, "display_name": name, "type": "ontology.entity",
                                "description": ",".join(_camel(column) for column in columns), "children": []}
                               for name, _, _, _, columns in spec.ONTOLOGY_ENTITIES],
                  "entitiesWithUserAuthoredDescriptions": [entity[0] for entity in spec.ONTOLOGY_ENTITIES]}
        parts = kept + [part(f"{prefix}{spec.ONTOLOGY}/ontology.json", json.dumps(config, indent=2))]
        operation(ctx, "agent-definition", lambda: ctx.fabric.call("POST", f"{url}/updateDefinition", {"definition": {"parts": parts}}))
    else:
        ctx.say("      note: no ontology in the workspace, so the agent is grounded on the semantic model only (--allow-preview ontology adds it)")
    ctx.fabric.call("POST", f"{url}/staging/publish", {"publishedDescription": spec.AGENT_DESCRIPTION})
    stamp(ctx, ontology=bool(ontology))


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(piece[:1].upper() + piece[1:] for piece in rest)


def probe_plan(ctx) -> Probe:
    if not item(ctx, "SemanticModel", spec.SEMANTIC_MODEL):
        return after("p2.semantic-model")
    found = item(ctx, "Plan", spec.PLAN)
    if found:
        return done(f"{spec.PLAN} ({found['id']}). Its planning sheet is yours to build: docs/34-manual-plan.md")
    # No list of regions is kept here. Version 2.0.0 blocked this step on a list that Microsoft's page no longer
    # shows; where the Plan item cannot be created, Fabric says so itself and the step reports its words.
    return todo()


def act_plan(ctx) -> None:
    operation(ctx, "plan", lambda: ctx.fabric.call("POST", f"workspaces/{ws(ctx)}/plans", {
        "displayName": spec.PLAN, "description": "Cost plan of the Liquid Pipeline Scenario Lab: modeled variable cost by planning period. Synthetic. Not a forecast."}))


def probe_plan_sheet(ctx) -> Probe:
    return todo() if item(ctx, "Plan", spec.PLAN) else after("p3.plan")


# ------------------------------------------------------------------------------------------ phase 4
def probe_thermal_run(ctx) -> Probe:
    if ctx.state.step("p1.gate").get("status") != "complete":
        return after("p1.gate")
    if not item(ctx, "DataPipeline", spec.THERMAL_PIPELINE):
        return after("p4.pipeline")
    run = ctx.state.step("p4.run").get("evidence", {}).get(f"job:{spec.THERMAL_PIPELINE}")
    if run and stamped(ctx, "p4.run"):
        return done(f"ran from {run.get('started')} to {run.get('ended')} (job {run.get('id')})")
    return todo("the pipeline has not run with the package as it is now" if run else "")


def act_thermal_run(ctx) -> None:
    run_job(ctx, ws(ctx), need_item(ctx, "DataPipeline", spec.THERMAL_PIPELINE)["id"], spec.THERMAL_PIPELINE, "Pipeline")
    stamp(ctx)


def probe_thermal_gate(ctx) -> Probe:
    if not item(ctx, "Notebook", THERMAL_NOTEBOOK):
        return after("p4.notebook")
    saved = ctx.state.step("p4.gate").get("evidence", {})
    gate = saved.get("gate") or {}
    if gate.get("passed") and stamped(ctx, "p4.gate") and saved.get("after_run") == (ctx.state.step("p4.run").get("evidence", {}).get(f"job:{spec.THERMAL_PIPELINE}") or {}).get("id"):
        return done(f"notebook 10 passed on {gate.get('written_utc')}: every row carries the label, and the measures match the expected ones")
    return todo()


def act_thermal_gate(ctx) -> None:
    label = f"thermal-{secrets.token_hex(4)}"
    notebook = need_item(ctx, "Notebook", THERMAL_NOTEBOOK)
    failure = None
    try:
        run_job(ctx, ws(ctx), notebook["id"], THERMAL_NOTEBOOK, "RunNotebook", {"deployment_label": {"value": label, "type": "string"}})
    except CloudError as error:
        failure = error
    found = read_gate(ctx, label, spec.THERMAL_GATE_FILE)
    if not found:
        raise Blocked(f"The thermal notebook {'did not pass: ' + str(failure) if failure else 'ran'}, and its result file was not found "
                      f"({spec.THERMAL_GATE_FILE.format(label=label)} in the Lakehouse).",
                      f"Open the notebook {THERMAL_NOTEBOOK} in the workspace, Recent runs, the last run: the cell that failed says why. Then run apply again.")
    if not found.get("every_row_labelled") or found.get("row_label") != spec.THERMAL_LABEL:
        raise Blocked("The thermal tables do not carry the label of invented observations on every row.",
                      "Nothing but the invented file of the package belongs in this illustration. docs/35-manual-thermal-illustration.md. Then run apply again.")
    if not found.get("passed"):
        said = "; ".join(found.get("differences", [])[:6]) or "no detail"
        raise Blocked(f"The thermal illustration did not pass its check. Notebook 10 found: {said}",
                      "The thermal tables are not what the shipped file of invented observations gives. Run the pipeline again (--resubmit p4.run), then apply again.")
    if not found.get("expected_measures_apply"):
        ctx.say("      note: the configuration or the observations file is not the shipped one, so only the label was verified")
    pipeline = (ctx.state.step("p4.run").get("evidence", {}).get(f"job:{spec.THERMAL_PIPELINE}") or {}).get("id")
    stamp(ctx, after_run=pipeline, gate={"passed": True, "label": label, "written_utc": found.get("written_utc"), "tables": len(found.get("tables", {})),
                                         "row_label": found.get("row_label"), "fitted_value": found.get("fitted_value")})


def probe_thermal_look(ctx) -> Probe:
    return todo() if item(ctx, "Notebook", THERMAL_NOTEBOOK) else after("p4.notebook")


# ------------------------------------------------------------------------------------------- catalogue
def catalogue(ctx) -> list:
    previews = sorted(name for name in ("ontology", "data-agent", "plan") if f"preview:{name}" in ctx.options.granted)
    thermal = ("flag:enable-thermal-illustration",)
    steps = [
        Step("pre.package", PREFLIGHT, "The package on this computer is whole and built from this repository", probe_package),
        Step("pre.signin", PREFLIGHT, "The Azure CLI is signed in", probe_signin),
        Step("pre.capacity", PREFLIGHT, "An existing Fabric capacity is chosen and can hold the workspace", probe_capacity),
        Step("p1.workspace", CORE, "The deployment's own workspace", probe_workspace, act_workspace, writes=f"creates the workspace {ctx.cfg.get('FABRIC_WORKSPACE_NAME')}"),
        Step("p1.lakehouse", CORE, f"The Lakehouse {spec.LAKEHOUSE}", inside(probe_lakehouse), act_lakehouse, writes="creates the Lakehouse"),
        Step("p1.environment", CORE, f"The environment {spec.ENVIRONMENT}, with the lab's library published in it", inside(probe_environment), act_environment,
             writes="creates the environment, sends it the wheel of this repository as a custom library, and publishes it"),
        Step("p1.notebooks", CORE, "The four notebooks of the batch, bound to the Lakehouse and attached to the environment", probe_notebooks("core", "p1.notebooks"),
             act_notebooks("core"), writes="imports 01, 02, 03 and 90; importing runs nothing"),
        Step("p1.pipeline", CORE, f"The pipeline {spec.BATCH_PIPELINE}", probe_pipeline(spec.BATCH_PIPELINE, "p1.pipeline", "p1.notebooks"),
             act_pipeline(spec.BATCH_PIPELINE), writes="creates the pipeline; creating runs nothing"),
        Step("p1.run", CORE, "The batch runs once: casebook, training, screening", inside(probe_batch_run), act_batch_run,
             writes="runs the pipeline; it writes the lab's tables to the Lakehouse, and notebook 02 mirrors its training to MLflow in the workspace "
                    "(an experiment and a registered model)", witness="p1.gate"),
        Step("p1.gate", CORE, "Notebook 90 verifies the tables against the expected measures", inside(probe_gate), act_gate,
             writes="runs notebook 90; it writes one small result file to the Lakehouse"),
        Step("p2.sql-endpoint", REPORT, "The SQL analytics endpoint of the Lakehouse is ready", inside(probe_sql_endpoint), act_sql_endpoint),
        Step("p2.sql-sync", REPORT, "The SQL analytics endpoint lists the tables that the batch wrote", inside(probe_sql_sync), act_sql_sync,
             writes="asks the SQL analytics endpoint to sync its metadata now; it changes no data"),
        Step("p2.semantic-model", REPORT, f"The semantic model {spec.SEMANTIC_MODEL}, Direct Lake", inside(probe_model), act_model, writes="creates the semantic model from its TMDL definition"),
        Step("p2.model-refresh", REPORT, "The semantic model is refreshed once, so that it points at the tables as they are", inside(probe_model_refresh), act_model_refresh,
             writes="asks Power BI for one refresh of the semantic model and waits for it"),
        Step("p2.report", REPORT, f"The report {spec.REPORT}", inside(probe_report), act_report, writes="creates the report from its PBIR definition, bound to the semantic model"),
        Step("p2.look", REPORT, f"You open the report and see that its {len(spec.REPORT_PAGES)} pages show data", inside(probe_look), optional=True,
             manual="Open the report in the workspace. Each page should show numbers; the first page should list nine studies, and a right-click on a\n"
                    "shortlist row should offer a drill-through to the engineering evidence.\n"
                    "If a page is empty or the report did not import: docs/31-manual-semantic-model-and-report.md."),
    ]
    if previews:
        steps.append(Step("p3.tenant-settings", IQ, "The tenant settings that the previews need are on", probe_tenant, manual=tenant_settings_text(ctx)))
    steps += [
        Step("p3.ontology", IQ, f"The ontology {spec.ONTOLOGY}, bound to the Lakehouse", inside(probe_ontology), act_ontology, needs=("preview:ontology",),
             writes="creates the ontology and writes its definition. Fabric makes a graph beside it"),
        Step("p3.data-agent", IQ, f"The read-only data agent {spec.DATA_AGENT}, published", inside(probe_agent), act_agent, needs=("preview:data-agent",),
             writes="creates the data agent, sets its instructions and sources, and publishes it"),
        Step("p3.plan", IQ, f"The Plan item {spec.PLAN}", inside(probe_plan), act_plan, needs=("preview:plan",),
             writes="creates the Plan item. Fabric makes a SQL database beside it, where the plan keeps what is typed into its sheet"),
        Step("p3.plan-sheet", IQ, "You build the planning sheet", inside(probe_plan_sheet), optional=True, needs=("preview:plan",),
             manual="docs/34-manual-plan.md: connect the plan to the semantic model and build the cost sheet. The first time is by hand.\n"
                    "Afterwards:  python tools/read_item_definition.py Plan     (saves what Fabric wrote, for a later unattended version)"),
        Step("p4.notebook", THERMAL, "The thermal notebook, bound to the Lakehouse", probe_notebooks("thermal", "p4.notebook"), act_notebooks("thermal"), needs=thermal,
             writes="imports 10; importing runs nothing"),
        Step("p4.pipeline", THERMAL, f"The pipeline {spec.THERMAL_PIPELINE}", probe_pipeline(spec.THERMAL_PIPELINE, "p4.pipeline", "p4.notebook"),
             act_pipeline(spec.THERMAL_PIPELINE), needs=thermal, writes="creates the pipeline; creating runs nothing"),
        Step("p4.run", THERMAL, "The illustration runs once from its pipeline, on the invented file", inside(probe_thermal_run), act_thermal_run, needs=thermal,
             writes="runs the pipeline; it stages the file of invented observations in the Lakehouse Files, reads it there and writes four thermal tables",
             witness="p4.gate"),
        Step("p4.gate", THERMAL, "Notebook 10 checks the label on every row and its measures", inside(probe_thermal_gate), act_thermal_gate, needs=thermal,
             writes="runs notebook 10 once more; it writes one small result file to the Lakehouse"),
        Step("p4.look", THERMAL, "You look at the illustration, and say what it is when you show it", inside(probe_thermal_look), optional=True, needs=thermal,
             manual=f"The four tables thermal_* are in the Lakehouse; every row says: {spec.THERMAL_LABEL}.\n"
                    "They are not in the semantic model, the report, the ontology or the data agent, and no status, rank or evidence uses them.\n"
                    "docs/35-manual-thermal-illustration.md says how to show them and what never to call them."),
    ]
    order = [PREFLIGHT, CORE, REPORT, IQ, THERMAL]
    if ctx.options.up_to:
        last = {"preflight": 0, "core": 1, "report": 2, "iq": 3, "thermal": 4}[ctx.options.up_to]
        steps = [step for step in steps if order.index(step.phase) <= last]
    return steps
