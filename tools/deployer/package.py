"""The offline check of the Fabric package: is what is on this computer whole, consistent, and built from this repository?

Nothing here reaches a network. It is the first step of every plan, and `python tools/package_check.py` runs it alone.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

import fabric_spec as spec

ALLOWED_MARKERS = {"WORKSPACE_ID", "LAKEHOUSE_ID", "SQL_ENDPOINT", "SQL_DATABASE", "SEMANTIC_MODEL_ID"}
# Markers of the disabled event templates. They are allowed only there, and nothing fills them in.
TEMPLATE_MARKERS = {"WORKSPACE_ID", "KQL_DATABASE_ID", "CONNECTION_NAME"}
TEMPLATES = "realtime/"
SECRET = re.compile(r"(?i)(SharedAccessKey\s*=|AccountKey\s*=|client_secret\s*[=:]\s*['\"][^'\"]{8,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.)")


def _build(root: Path):
    sys.path.insert(0, str(root / "tools"))
    sys.path.insert(0, str(root))
    import build_fabric
    return build_fabric


def digest(root: Path) -> str:
    """Names the package as it is on this computer: the manifest (which holds the hash of every generated file) and the configuration."""
    out = hashlib.sha256()
    for path in (root / "fabric" / "manifest.json", root / "config" / "lab.json", root / "fabric" / "expected-measures.json"):
        out.update(path.read_bytes())
    return out.hexdigest()[:16]


def count(root: Path) -> int:
    return len(json.loads((root / "fabric" / "manifest.json").read_text(encoding="utf-8"))["files"]) + 1


def problems(root: Path) -> list:
    """Everything that is wrong with the package, as sentences. An empty list means it is whole."""
    root = Path(root)
    out: list = []
    fabric = root / "fabric"
    if not (fabric / "manifest.json").exists():
        return ["fabric/manifest.json is missing: run python tools/build_fabric.py"]
    build = _build(root)
    files = build.everything()
    for path, content in files.items():
        target = fabric / path
        if not target.exists():
            out.append(f"fabric/{path} is missing")
        elif target.read_bytes() != build.as_bytes(content):
            out.append(f"fabric/{path} differs from what the build writes")
    from scenario_lab import config, contracts
    cfg = config.load(root / "config" / "lab.json")
    expected = fabric / "expected-measures.json"
    if not expected.exists():
        out.append("fabric/expected-measures.json is missing: run python lab.py run, then python lab.py expected")
    elif json.loads(expected.read_text(encoding="utf-8")).get("config_hash") != cfg.config_hash:
        out.append("fabric/expected-measures.json is not for config/lab.json as it is now: run python lab.py run, then python lab.py expected")
    columns = {name: {column.name for column in entry.columns} for name, entry in contracts.TABLES.items()}
    measures = {(table, name) for table, rows in spec.MEASURES.items() for name, _, _, _ in rows}

    def known(reference: str, where: str) -> None:
        table, _, column = reference.partition(".")
        if column not in columns.get(table, ()):
            out.append(f"{where}: {reference} is not a column of the data contracts")

    for table in spec.MODEL_TABLES:
        if table not in columns:
            out.append(f"semantic model: table {table} is not in the data contracts")
    for name, source, target in spec.MODEL_RELATIONSHIPS:
        known(source, f"semantic model relationship {name}")
        known(target, f"semantic model relationship {name}")
        for side in (source, target):
            if side.split(".")[0] not in spec.MODEL_TABLES:
                out.append(f"semantic model relationship {name}: {side.split('.')[0]} is not a table of the model")
    for page, _, visuals in spec.REPORT_PAGES:
        for visual in visuals:
            for fields in visual.get("fields", {}).values():
                for kind, table, name in fields:
                    if table not in spec.MODEL_TABLES:
                        out.append(f"report page {page}: {table} is not a table of the semantic model")
                    elif kind == "column" and name not in columns[table]:
                        out.append(f"report page {page}: {table}.{name} is not a column")
                    elif kind == "measure" and (table, name) not in measures:
                        out.append(f"report page {page}: [{name}] is not a measure of {table}")
    entities = {entity[0] for entity in spec.ONTOLOGY_ENTITIES}
    for name, _, table, key, properties in spec.ONTOLOGY_ENTITIES:
        for column in [key] + properties:
            known(f"{table}.{column}", f"ontology entity {name}")
        if key not in properties:
            out.append(f"ontology entity {name}: its key {key} is not among its properties")
    relationships = {name for name, _, _ in spec.ONTOLOGY_TABLE_RELATIONSHIPS}
    for name, source, target in spec.ONTOLOGY_TABLE_RELATIONSHIPS:
        known(source, f"ontology relationship {name}")
        known(target, f"ontology relationship {name}")
    for name, source, target, backing in spec.ONTOLOGY_ENTITY_RELATIONSHIPS:
        if source not in entities or target not in entities:
            out.append(f"ontology relationship {name}: {source} or {target} is not an entity")
        for line in backing:
            key, _, value = line.partition(": ")
            if key in ("relationship", "fromRelationship", "toRelationship") and value not in relationships:
                out.append(f"ontology relationship {name}: {value} is not a table relationship")
    for table in spec.AGENT_TABLES:
        if table not in spec.MODEL_TABLES:
            out.append(f"data agent: {table} is not a table of the semantic model")
    for path in sorted(fabric.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(fabric).as_posix()
        if path.suffix == ".whl":
            out += _wheel(relative, path, root, build)
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix in (".json", ".ipynb", ".pbir", ".pbism", ".pbip") or path.name in (".platform",) or path.name.endswith(".template"):
            try:
                document = json.loads(text)
            except ValueError as error:
                out.append(f"fabric/{relative} is not valid JSON: {error}")
                continue
            if path.suffix == ".ipynb":
                out += _notebook(relative, document, root)
        for marker in set(re.findall(r"\{\{([A-Z_]+)(?::[^}]*)?\}\}", text)):
            if marker not in (TEMPLATE_MARKERS if relative.startswith(TEMPLATES) else ALLOWED_MARKERS | {"NOTEBOOK"}):
                out.append(f"fabric/{relative} holds the unknown marker {{{{{marker}}}}}")
        if relative.startswith(TEMPLATES):
            out += _template(relative, text)
        if SECRET.search(text) and "notebooks/" not in relative:
            out.append(f"fabric/{relative} holds something that looks like a secret")
    for name, entry in spec.PIPELINES.items():
        for _, notebook, _ in entry["activities"]:
            if notebook not in spec.NOTEBOOKS:
                out.append(f"pipeline {name}: {notebook} is not a notebook of the package")
    return out


def _template(relative: str, text: str) -> list:
    """The event templates must stay what they are: disabled, with no source, and with nothing filled in."""
    out = []
    if relative.endswith(".kql"):
        live = [row for row in text.splitlines() if row.strip() and not row.lstrip().startswith("//")]
        if live:
            out.append(f"fabric/{relative} holds a command that is not commented out: {live[0][:60]}")
    if relative.endswith("eventstream.template.json"):
        document = json.loads(text)
        definition = document.get("definition", {})
        if document.get("enabled") is not False or definition.get("sources") or definition.get("streams") or \
                any(destination.get("inputNodes") for destination in definition.get("destinations", [])):
            out.append(f"fabric/{relative} is no longer a disabled template without a source")
    return out


def _wheel(relative: str, path: Path, root: Path, build) -> list:
    """The wheel must hold the library of this repository and nothing else, and be the file the environment descriptor names."""
    out = []
    raw = path.read_bytes()
    try:
        about = json.loads((root / "fabric" / "environment" / "environment.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        about = {}
    if path.name != about.get("wheel") or hashlib.sha256(raw).hexdigest() != about.get("sha256"):
        out.append(f"fabric/{relative} is not the wheel that fabric/environment/environment.json names")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            held = {name: archive.read(name) for name in archive.namelist()}
    except zipfile.BadZipFile:
        return out + [f"fabric/{relative} is not a wheel: it cannot be opened as an archive"]
    wanted = build.wheel_members()
    for name, data in wanted.items():
        if held.get(name) != data:
            out.append(f"fabric/{relative}: {name} inside it is not the file of this repository")
    about_itself = {name for name in held if ".dist-info/" in name}
    extra = sorted(set(held) - set(wanted) - about_itself)
    if extra:
        out.append(f"fabric/{relative} holds files that are not the library: {', '.join(extra[:5])}")
    if sorted(name.rsplit("/", 1)[-1] for name in about_itself) != ["METADATA", "RECORD", "WHEEL", "top_level.txt"]:
        out.append(f"fabric/{relative}: its description (.dist-info) is not the four files the build writes")
    return out


def _notebook(relative: str, document: dict, root: Path) -> list:
    from scenario_lab import bundle
    out = []
    cells = document.get("cells", [])
    code = ["".join(cell.get("source", [])) for cell in cells if cell.get("cell_type") == "code"]
    if sum(1 for cell in cells if "parameters" in (cell.get("metadata") or {}).get("tags", [])) != 1:
        out.append(f"fabric/{relative} must have exactly one cell tagged parameters")
    if any(cell.get("outputs") for cell in cells if cell.get("cell_type") == "code"):
        out.append(f"fabric/{relative} holds outputs of a run")
    joined = "\n".join(code)
    if re.search(r"^\s*[%!]", joined, re.M):
        out.append(f"fabric/{relative} uses a magic or a shell command")
    match = re.search(r'LIBRARY_DIGEST = "([0-9a-f]{64})"', joined)
    if not match or match.group(1) != bundle.digest():
        out.append(f"fabric/{relative} was not written for the library of this repository as it is now")
    everything = "\n".join("".join(cell.get("source", [])) for cell in cells)
    if re.search(r"[A-Za-z0-9+/=]{200,}", everything) or re.search(r"\b(b64decode|a2b_base64|marshal|exec|eval|compile)\s*\(", joined):
        out.append(f"fabric/{relative} holds encoded text or code that builds code: a notebook of this package holds code that can be read, and calls the library")
    if set(document.get("metadata", {}).get("dependencies", {})) != {"lakehouse", "environment"}:
        out.append(f"fabric/{relative} must name a default Lakehouse and an environment in its metadata, for the runner to fill in")
    if SECRET.search(joined):
        out.append(f"fabric/{relative} holds something that looks like a secret")
    if re.search(r"\b(sempy|azure\.|eventhub|requests|urllib|socket|websocket|notebookutils|mssparkutils|subprocess)\b", joined):
        out.append(f"fabric/{relative} reaches for a service, a stream or the network")
    if re.search(r"\bimport mlflow\b|\bmlflow\.", joined) and not relative.endswith("02_train_evaluate.ipynb"):
        out.append(f"fabric/{relative} speaks to MLflow; only the last cell of the training notebook may, as a mirror")
    return out
