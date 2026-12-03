"""A stand-in workspace on this computer, for `--offline` rehearsals and for the tests. It reaches no network.

The stand-in answers the calls that the steps make, keeps what they create in one JSON file beside the deployment's
checkpoint, and is strict about what it is given: a definition must decode, its markers must have been filled in,
and what it names (a notebook in a pipeline, the semantic model of a report, the Lakehouse of an ontology) must
exist. A job is not pretended: the notebooks' own cells run, through offline_notebook.py.

The stand-in has no Eventhouse, no KQL database and no eventstream, and it answers 404 to a request for one: the
package deploys none, and a runner that tried would fail its rehearsal.

A rehearsal therefore proves the runner's logic, the package's consistency and the notebooks' code. It proves
NOTHING about Fabric: whether the service accepts a definition is learned only on a tenant.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

import fabric_spec as spec

from .cloud import CloudError
from .names import DEFAULT_API

USER, TENANT = "rehearsal@offline.invalid", "00000000-0000-4000-8000-0000000000aa"
COLLECTIONS = {"lakehouses": "Lakehouse", "notebooks": "Notebook", "dataPipelines": "DataPipeline", "semanticModels": "SemanticModel", "reports": "Report",
               "ontologies": "Ontology", "dataAgents": "DataAgent", "plans": "Plan", "environments": "Environment", "sqlEndpoints": "SQLEndpoint"}
LRO = {"semanticModels", "ontologies", "lakehouses"}          # answered with 202 and an operation, to rehearse that path too


class Refusal(CloudError):
    """The stand-in refuses what Fabric would be expected to refuse."""


class World:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.path = self.folder / "offline-world.json"
        self.lakehouse = self.folder / "offline-lakehouse"
        self.data = {"capacities": [{"id": "00000000-0000-4000-8000-00000000c001", "displayName": "offline-capacity", "sku": "F16", "region": "Central US", "state": "Active"}],
                     "workspaces": [], "items": {}, "jobs": {}, "operations": {}, "agents": {}, "environments": {}, "refreshes": {}, "counter": 0}
        if self.path.exists():
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1) + "\n", encoding="utf-8")

    def new_id(self, kind: str) -> str:
        self.data["counter"] += 1
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"offline/{kind}/{self.data['counter']}"))


class OfflineAz:
    subscription = ""

    def account(self) -> dict:
        return {"user": {"name": USER}, "tenantId": TENANT, "id": "00000000-0000-4000-8000-0000000000bb", "name": "offline rehearsal"}

    def token(self, resource: str) -> str:
        return "offline-rehearsal-no-token"


def _decode(parts: list) -> dict:
    out = {}
    for one in parts or []:
        if one.get("payloadType") != "InlineBase64":
            raise Refusal(f"The part {one.get('path')} is not InlineBase64.", 400)
        try:
            out[one["path"]] = base64.b64decode(one["payload"], validate=True).decode("utf-8")
        except Exception:      # noqa: BLE001
            raise Refusal(f"The part {one.get('path')} does not decode.", 400) from None
        if re.search(r"\{\{[A-Za-z_:0-9]+\}\}", out[one["path"]]):
            raise Refusal(f"The part {one['path']} still holds a marker that was not filled in.", 400)
    return out


class OfflineFabric:
    api = DEFAULT_API

    def __init__(self, world: World, say=None):
        self.world, self._say = world, say or (lambda text: None)

    # --------------------------------------------------------------------------------- the three verbs
    def get(self, path: str):
        return self.call("GET", path)[2]

    def listing(self, path: str) -> list:
        return (self.get(path) or {}).get("value", [])

    def call(self, method: str, path: str, body=None, raw: bytes | None = None):
        path = path.replace(self.api + "/", "").lstrip("/")
        path, _, query = path.partition("?")
        self._raw = raw
        try:
            status, headers, payload = self._route(method, path.rstrip("/"), query, body or {})
        finally:
            self.world.save()
        return status, headers, payload

    # ------------------------------------------------------------------------------------------ routes
    def _items(self, ws: str) -> list:
        return self.world.data["items"].setdefault(ws, [])

    def _item(self, ws: str, item_id: str) -> dict:
        found = next((one for one in self._items(ws) if one["id"] == item_id), None)
        if not found:
            raise Refusal(f"The Fabric API answered 404: EntityNotFound. No item {item_id}.", 404)
        return found

    def _named(self, ws: str, kind: str, name: str):
        return next((one for one in self._items(ws) if one["type"] == kind and one["displayName"] == name), None)

    def _add(self, ws: str, kind: str, name: str, **more) -> dict:
        if self._named(ws, kind, name):
            raise Refusal(f"The Fabric API answered 409: ItemDisplayNameAlreadyInUse. {kind} {name} exists.", 409, "ItemDisplayNameAlreadyInUse")
        entry = {"id": self.world.new_id(kind), "type": kind, "displayName": name, "workspaceId": ws, **more}
        self._items(ws).append(entry)
        return entry

    def _public(self, entry: dict) -> dict:
        return {key: entry[key] for key in ("id", "type", "displayName", "workspaceId", "description") if key in entry}

    def _accepted(self, result) -> tuple:
        operation = self.world.new_id("operation")
        self.world.data["operations"][operation] = result
        return 202, {"Location": f"{self.api}/operations/{operation}", "Retry-After": "1"}, None

    def _route(self, method: str, path: str, query: str, body: dict):
        data = self.world.data
        if path == "capacities":
            return 200, {}, {"value": data["capacities"]}
        if path == "workspaces" and method == "GET":
            return 200, {}, {"value": [{"id": one["id"], "displayName": one["displayName"]} for one in data["workspaces"]]}
        if path == "workspaces" and method == "POST":
            if not any(one["id"] == body.get("capacityId") for one in data["capacities"]):
                raise Refusal("The Fabric API answered 400: the capacity is not one you can use.", 400)
            entry = {"id": self.world.new_id("workspace"), "displayName": body["displayName"], "description": body.get("description", ""), "capacityId": body["capacityId"]}
            data["workspaces"].append(entry)
            return 201, {}, entry
        match = re.fullmatch(r"operations/([^/]+)(/result)?", path)
        if match:
            if match.group(1) not in data["operations"]:
                raise Refusal("The Fabric API answered 404.", 404)
            result = data["operations"][match.group(1)]
            if match.group(2):
                if result is None:
                    raise Refusal("The Fabric API answered 400: the operation has no result.", 400)
                return 200, {}, result
            return 200, {}, {"status": "Succeeded"}
        match = re.fullmatch(r"workspaces/([^/]+)(?:/(.*))?", path)
        if not match or not any(one["id"] == match.group(1) for one in data["workspaces"]):
            raise Refusal(f"The Fabric API answered 404 to {path}.", 404)
        ws, rest = match.group(1), match.group(2) or ""
        if not rest:
            return 200, {}, next(one for one in data["workspaces"] if one["id"] == ws)
        if rest == "items":
            return 200, {}, {"value": [self._public(one) for one in self._items(ws)]}
        return self._inside(method, ws, rest, query, body)

    def _inside(self, method: str, ws: str, rest: str, query: str, body: dict):
        match = re.fullmatch(r"items/([^/]+)/jobs/instances(?:/([^/]+))?", rest)
        if match:
            return self._jobs(method, ws, match.group(1), match.group(2), query, body)
        collection, _, tail = rest.partition("/")
        if collection not in COLLECTIONS:
            raise Refusal(f"The Fabric API answered 404 to {rest}.", 404)
        kind = COLLECTIONS[collection]
        if not tail and method == "GET":
            return 200, {}, {"value": [self._public(one) for one in self._items(ws) if one["type"] == kind]}
        if not tail and method == "POST":
            return self._create(ws, collection, kind, body)
        item_id, _, action = tail.partition("/")
        entry = self._item(ws, item_id)
        if not action and method == "GET":
            return 200, {}, {**self._public(entry), "properties": entry.get("properties", {})}
        if action == "updateDefinition" and method == "POST":
            self._define(ws, entry, body.get("definition") or {})
            return self._accepted(None) if collection in LRO else (200, {}, None)
        if action == "getDefinition" and method == "POST":
            parts = [{"path": name, "payload": base64.b64encode(text.encode("utf-8")).decode("ascii"), "payloadType": "InlineBase64"}
                     for name, text in sorted(entry.get("definition", {}).items())]
            return 200, {}, {"definition": {"parts": parts}}
        if kind == "DataAgent" and action.startswith("staging/"):
            return self._agent(method, ws, entry, action[len("staging/"):], query, body)
        if kind == "Environment":
            return self._environment(method, ws, entry, action, query)
        if kind == "SQLEndpoint" and action == "refreshMetadata" and method == "POST":
            faults = self.world.data.get("faults", {})          # a test can ask the stand-in to answer as Fabric does when a sync goes wrong
            tables = sorted(path.stem for path in (self.world.lakehouse / "Tables").glob("*.pickle") if path.stem != faults.get("sql_sync_missing"))
            rows = [{"tableName": name, "status": "Success", "startDateTime": _now(), "endDateTime": _now(), "lastSuccessfulSyncDateTime": _now()} for name in tables]
            for row in rows:
                if row["tableName"] == faults.get("sql_sync_failure"):
                    row.update(status="Failure", error={"errorCode": "DeltaTableNotFound", "message": f"Delta table 'Tables/{row['tableName']}/_delta_log' not found."})
                    row.pop("lastSuccessfulSyncDateTime")
            return self._accepted({"value": rows})
        raise Refusal(f"The stand-in workspace has no answer for {method} {rest}.", 404)

    def _environment(self, method: str, ws: str, entry: dict, action: str, query: str):
        """An environment as far as the runner uses one: a library is staged, the staging is published, the published are listed."""
        held = self.world.data.setdefault("environments", {}).setdefault(entry["id"], {"staged": {}, "published": {}})
        match = re.fullmatch(r"staging/libraries/([^/]+)", action)
        if match and method == "POST":
            name, raw = match.group(1), self._raw
            if not raw or not name.endswith((".whl", ".py", ".jar", ".tar.gz")):
                raise Refusal("The Fabric API answered 400: EnvironmentValidationFailed. Provide a library with a valid format, as a file.", 400, "EnvironmentValidationFailed")
            target = self.world.folder / "offline-environment" / entry["id"] / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            held["staged"][name] = hashlib.sha256(raw).hexdigest()
            return 200, {}, None
        if action == "staging/publish" and method == "POST":
            if query.lower() != "beta=false":
                raise Refusal("The stand-in expects the release contract of the publish call: beta=false.", 400)
            state = self.world.data.get("faults", {}).get("publish_state", "Success")
            if state == "Success":
                held["published"] = dict(held["staged"])
            entry["properties"] = {"publishDetails": {"state": state, "componentPublishInfo": {"sparkLibraries": {"state": state}}}}
            return self._accepted(None)
        if action == "libraries" and method == "GET":
            if not held["published"]:
                raise Refusal("The Fabric API answered 404: EnvironmentLibrariesNotFound.", 404, "EnvironmentLibrariesNotFound")
            return 200, {}, {"customLibraries": {"wheelFiles": sorted(name for name in held["published"] if name.endswith(".whl"))}}
        raise Refusal(f"The stand-in workspace has no answer for {method} {action} on an environment.", 404)

    def _create(self, ws: str, collection: str, kind: str, body: dict):
        name = body.get("displayName")
        if not name:
            raise Refusal("The Fabric API answered 400: displayName is required.", 400)
        entry = self._add(ws, kind, name, description=body.get("description", ""))
        if kind == "Lakehouse":
            endpoint = self._add(ws, "SQLEndpoint", name)
            entry["properties"] = {"sqlEndpointProperties": {"provisioningStatus": "Success", "id": endpoint["id"],
                                                             "connectionString": "offline-rehearsal.datawarehouse.fabric.microsoft.com"}}
        elif kind == "Ontology":
            self._add(ws, "GraphModel", f"{name}_graph_{entry['id'][:8]}")
        elif kind == "Plan":
            self._add(ws, "SQLDatabase", f"{name}_db_{entry['id'][:8]}")
        elif kind == "DataAgent":
            self.world.data["agents"][entry["id"]] = {"settings": {}, "datasources": [], "selected": {}, "published": False}
        elif kind == "Environment":         # the stand-in shows a new, empty environment as published, so that the runner must read the libraries
            entry["properties"] = {"publishDetails": {"state": "Success"}}
        if body.get("definition"):
            self._define(ws, entry, body["definition"])
        elif kind in ("Notebook", "DataPipeline", "SemanticModel", "Report"):
            raise Refusal(f"The stand-in expects a {kind} to come with its definition.", 400)
        return self._accepted(self._public(entry)) if collection in LRO else (201, {}, self._public(entry))

    def _define(self, ws: str, entry: dict, definition: dict) -> None:
        """Keeps a definition after checking it as far as this computer can."""
        parts = _decode(definition.get("parts"))
        kind = entry["type"]
        ids = {one["id"]: one for one in self._items(ws)}

        def require(*names):
            missing = [name for name in names if name not in parts]
            if missing:
                raise Refusal(f"The definition of {entry['displayName']} lacks {missing}.", 400)

        if kind == "Notebook":
            require("notebook-content.ipynb")
            document = json.loads(parts["notebook-content.ipynb"])
            house = (document.get("metadata", {}).get("dependencies", {}).get("lakehouse") or {})
            if ids.get(house.get("default_lakehouse"), {}).get("type") != "Lakehouse" or house.get("default_lakehouse_workspace_id") != ws:
                raise Refusal(f"The notebook {entry['displayName']} is not bound to a Lakehouse of this workspace.", 400)
            attached = (document.get("metadata", {}).get("dependencies", {}).get("environment") or {})
            if ids.get(attached.get("environmentId"), {}).get("type") != "Environment" or attached.get("workspaceId") != ws:
                raise Refusal(f"The notebook {entry['displayName']} is not attached to an environment of this workspace.", 400)
        elif kind == "DataPipeline":
            require("pipeline-content.json")
            for activity in json.loads(parts["pipeline-content.json"])["properties"]["activities"]:
                properties = activity["typeProperties"]
                if activity["type"] != "TridentNotebook" or ids.get(properties["notebookId"], {}).get("type") != "Notebook" or properties["workspaceId"] != ws:
                    raise Refusal(f"The activity {activity['name']} does not name a notebook of this workspace.", 400)
        elif kind == "SemanticModel":
            require("definition.pbism", "definition/model.tmdl", "definition/expressions.tmdl", "definition/database.tmdl")
            endpoint = next(one for one in self._items(ws) if one["type"] == "Lakehouse")["properties"]["sqlEndpointProperties"]
            if endpoint["connectionString"] not in parts["definition/expressions.tmdl"] or endpoint["id"] not in parts["definition/expressions.tmdl"]:
                raise Refusal("The semantic model does not point at the SQL analytics endpoint of this workspace's Lakehouse.", 400)
            for table in re.findall(r"^ref table (\S+)$", parts["definition/model.tmdl"], re.M):
                if f"definition/tables/{table}.tmdl" not in parts:
                    raise Refusal(f"The model refers to table {table}, which has no definition.", 400)
            entry["tables"] = re.findall(r"^ref table (\S+)$", parts["definition/model.tmdl"], re.M)
        elif kind == "Report":
            require("definition.pbir", "definition/report.json", "definition/version.json", "definition/pages/pages.json")
            binding = json.loads(parts["definition.pbir"])["datasetReference"]
            model = (binding.get("byConnection") or {}).get("connectionString", "").replace("semanticmodelid=", "")
            if "byPath" in binding or ids.get(model, {}).get("type") != "SemanticModel":
                raise Refusal("The report must name a semantic model of this workspace by connection: the Fabric API takes no byPath reference.", 400)
            for page in json.loads(parts["definition/pages/pages.json"])["pageOrder"]:
                if f"definition/pages/{page}/page.json" not in parts:
                    raise Refusal(f"The report lists page {page}, which has no definition.", 400)
        elif kind == "Ontology":
            require("model.tmdl", "database.tmdl", "expressions.tmdl", "relationships.tmdl", "entityRelationships.tmdl", "namespaces/default.tmdl")
            house = next(one for one in self._items(ws) if one["type"] == "Lakehouse")
            for table in re.findall(r"^ref table (\S+)$", parts["model.tmdl"], re.M):
                text = parts.get(f"tables/{table}.tmdl", "")
                if f"annotation ONT_WorkspaceId = {ws}" not in text or f"annotation ONT_ItemId = {house['id']}" not in text:
                    raise Refusal(f"The ontology's table {table} is not bound to the Lakehouse of this workspace.", 400)
            for name in re.findall(r"^ref entity (\S+)$", parts["model.tmdl"], re.M):
                if f"entities/{name}.tmdl" not in parts:
                    raise Refusal(f"The ontology refers to entity {name}, which has no definition.", 400)
        elif kind == "DataAgent":
            for name, text in parts.items():
                if name.endswith("/ontology.json") and ids.get(json.loads(text)["artifactId"], {}).get("type") != "Ontology":
                    raise Refusal("The data agent names an ontology that is not in this workspace.", 400)
        entry["definition"] = parts

    def _agent(self, method: str, ws: str, entry: dict, action: str, query: str, body: dict):
        agent = self.world.data["agents"][entry["id"]]
        if action == "settings" and method == "PATCH":
            agent["settings"].update(body)
            return 200, {}, agent["settings"]
        if action == "datasources" and method == "GET":
            return 200, {}, {"value": agent["datasources"]}
        if action == "datasources" and method == "POST":
            target = self._item(ws, body["itemReference"]["itemId"])
            if target["type"] == "Ontology":
                raise Refusal("The datasources call does not take an ontology.", 400)
            agent["datasources"].append({"id": self.world.new_id("datasource"), "type": body["type"], "itemReference": body["itemReference"]})
            return 201, {}, agent["datasources"][-1]
        match = re.fullmatch(r"datasources/([^/]+)/elements", action)
        if match:
            source = next(one for one in agent["datasources"] if one["id"] == match.group(1))
            tables = self._item(ws, source["itemReference"]["itemId"]).get("tables", [])
            if method == "GET":
                return 200, {}, {"value": [{"id": f"t-{name}", "displayName": name, "type": "Table", "isSelected": agent["selected"].get(f"t-{name}", False)} for name in tables]}
            agent["selected"][query.replace("id=", "")] = bool(body.get("isSelected"))
            return 200, {}, None
        if action == "publish" and method == "POST":
            if not agent["settings"].get("aiInstructions") or not agent["datasources"]:
                raise Refusal("A data agent without instructions or without a data source cannot be published.", 400)
            agent["published"] = True
            return 200, {}, None
        raise Refusal(f"The stand-in workspace has no answer for {method} staging/{action}.", 404)

    # -------------------------------------------------------------------------------------------- jobs
    def _jobs(self, method: str, ws: str, item_id: str, job: str | None, query: str, body: dict):
        held = self.world.data["jobs"].setdefault(item_id, [])
        if method == "GET" and job:
            found = next((one for one in held if one["id"] == job), None)
            if not found:
                raise Refusal("The Fabric API answered 404.", 404)
            return 200, {}, found
        if method == "GET":
            return 200, {}, {"value": held}
        entry = self._item(ws, item_id)
        parameters = {name: value["value"] for name, value in ((body.get("executionData") or {}).get("parameters") or {}).items()}
        wanted = {"jobType=Pipeline": "DataPipeline", "jobType=RunNotebook": "Notebook"}.get(query)
        if wanted != entry["type"]:
            raise Refusal(f"The job type of the request does not fit a {entry['type']}.", 400)
        instance = {"id": self.world.new_id("job"), "status": "Completed", "startTimeUtc": _now(), "endTimeUtc": None, "failureReason": None}
        if entry["type"] == "DataPipeline":
            for activity in json.loads(entry["definition"]["pipeline-content.json"])["properties"]["activities"]:
                more = {name: value["value"] for name, value in (activity["typeProperties"].get("parameters") or {}).items()}
                problem = self._run(ws, self._item(ws, activity["typeProperties"]["notebookId"]), more)
                if problem:
                    instance.update(status="Failed", failureReason={"errorCode": "ActivityFailed", "message": f"{activity['name']}: {problem}"})
                    break
        else:
            problem = self._run(ws, entry, parameters)
            if problem:
                instance.update(status="Failed", failureReason={"errorCode": "NotebookFailed", "message": problem})
        instance["endTimeUtc"] = _now()
        held.append(instance)
        return 202, {"Location": f"{self.api}/workspaces/{ws}/items/{item_id}/jobs/instances/{instance['id']}"}, None

    def _run(self, ws: str, notebook: dict, parameters: dict) -> str:
        """Runs a notebook's own cells on this computer. Returns what went wrong, or nothing."""
        folder = self.world.lakehouse
        folder.mkdir(parents=True, exist_ok=True)
        source = folder / f"{notebook['displayName']}.ipynb"
        source.write_text(notebook["definition"]["notebook-content.ipynb"], encoding="utf-8")
        self._say(f"      . rehearsal: running the cells of {notebook['displayName']} on this computer")
        command = [sys.executable, str(Path(__file__).with_name("offline_notebook.py")), str(source), str(folder), json.dumps(parameters)]
        attached = json.loads(notebook["definition"]["notebook-content.ipynb"])["metadata"]["dependencies"]["environment"]["environmentId"]
        published = self.world.data.get("environments", {}).get(attached, {}).get("published", {})
        wheels = sorted(name for name in published if name.endswith(".whl"))
        if wheels:                          # what the session gets is what was published, byte for byte: the file the runner sent
            command.append(str(self.world.folder / "offline-environment" / attached / wheels[-1]))
        done = subprocess.run(command, capture_output=True, text=True, timeout=1800)
        told = folder / "mlflow-stand-in.json"
        if told.exists():                   # what the notebook told the stand-in for MLflow becomes items, as it would in a workspace
            log = json.loads(told.read_text(encoding="utf-8"))
            for kind, names in (("MLExperiment", [log.get("experiment")]), ("MLModel", [one["name"] for one in log.get("registered", [])])):
                for name in names:
                    if name and not self._named(ws, kind, name):
                        self._add(ws, kind, name)
        return "" if done.returncode == 0 else (done.stderr or done.stdout).strip().splitlines()[-1][:400]


def _now() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class OfflineOneLake:
    def __init__(self, world: World):
        self.world = world

    def read(self, workspace_id: str, item_id: str, path: str) -> bytes | None:
        target = self.world.lakehouse / path
        return target.read_bytes() if target.exists() else None


class OfflinePowerBI:
    """The one refresh of the semantic model, stood in for: it is taken and it completes."""

    def __init__(self, world: World):
        self.world = world

    def _model(self, workspace_id: str, model_id: str) -> list:
        if not any(one["id"] == model_id and one["type"] == "SemanticModel" for one in self.world.data["items"].get(workspace_id, [])):
            raise CloudError("Power BI answered 404: the semantic model is not in the workspace.", 404)
        return self.world.data.setdefault("refreshes", {}).setdefault(model_id, [])

    def refresh(self, workspace_id: str, model_id: str) -> None:
        status = self.world.data.get("faults", {}).get("refresh_status", "Completed")
        entry = {"requestId": self.world.new_id("refresh"), "refreshType": "ViaApi", "status": status, "startTime": _now(), "endTime": _now()}
        if status != "Completed":
            entry["serviceExceptionJson"] = '{"errorCode":"ModelRefreshFailed_CredentialsNotSpecified"}'
        self._model(workspace_id, model_id).append(entry)
        self.world.save()

    def latest(self, workspace_id: str, model_id: str) -> dict:
        held = self._model(workspace_id, model_id)
        return held[-1] if held else {}


def companions_expected() -> list:
    return [kind for kind, _, _ in spec.COMPANIONS]
