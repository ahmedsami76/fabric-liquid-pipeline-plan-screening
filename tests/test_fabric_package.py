"""Tests of the Fabric package and of the deployment runner, all offline:  python -m unittest discover -s tests

The runner is exercised against the stand-in workspace of tools/deployer/offline.py. That proves the runner's logic,
the package's consistency and the notebooks' own code. It proves nothing about Fabric itself.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import build_fabric      # noqa: E402
import fabric_spec as spec      # noqa: E402
from deployer import cli, cloud, core, names, offline, package, steps      # noqa: E402
from scenario_lab import contracts, views      # noqa: E402

PREVIEWS = ["--allow-preview", "ontology", "--allow-preview", "data-agent", "--allow-preview", "plan", "--enable-thermal-illustration"]


def copy_of_repository() -> Path:
    folder = Path(tempfile.mkdtemp(prefix="scenario-lab-runner-"))
    shutil.copytree(ROOT, folder / "repo", ignore=shutil.ignore_patterns("out", ".deploy", ".git", "__pycache__", "docs"))
    return folder / "repo"


def run(root: Path, *argv) -> tuple[int, str]:
    out = io.StringIO()
    code = cli.main([*argv, "--root", str(root)], out=out)
    return code, out.getvalue()


def digest_of(text: str) -> str:
    return re.search(r"^Plan ([0-9a-f]{12})$", text, re.M).group(1)


class Package(unittest.TestCase):
    def test_the_generated_files_are_the_ones_the_build_writes(self):
        self.assertEqual(build_fabric.main(["--check"]), 0)
        self.assertEqual(package.problems(ROOT), [])

    def test_a_changed_file_is_noticed(self):
        root = copy_of_repository()
        try:
            target = root / "fabric" / "pipelines" / "pl_scenario_lab_batch.json"
            target.write_text(target.read_text(encoding="utf-8").replace("Succeeded", "Completed"))
            (root / "fabric" / "notebooks" / "stray.ipynb").write_text("{}", encoding="utf-8")
            found = package.problems(root)
            self.assertTrue(any("pl_scenario_lab_batch.json differs" in row for row in found))
            self.assertTrue(any("stray.ipynb" in row for row in found))
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)

    def test_expected_measures_must_belong_to_the_configuration(self):
        root = copy_of_repository()
        try:
            config = root / "config" / "lab.json"
            config.write_text(config.read_text(encoding="utf-8").replace('"seed": 20261216', '"seed": 20261217'))
            self.assertTrue(any("expected-measures.json is not for config/lab.json" in row for row in package.problems(root)))
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)

    def test_notebooks_run_nothing_on_import_reach_nothing_and_hold_no_secret(self):
        paths = sorted((ROOT / "fabric" / "notebooks").glob("*.ipynb"))
        self.assertEqual([path.stem for path in paths], sorted(spec.NOTEBOOKS))
        for path in paths:
            document = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(document["nbformat"], 4)
            tagged = [cell for cell in document["cells"] if "parameters" in cell["metadata"].get("tags", [])]
            self.assertEqual(len(tagged), 1, path.name)
            self.assertFalse(any(cell.get("outputs") for cell in document["cells"]), path.name)
            code = "\n".join("".join(cell["source"]) for cell in document["cells"] if cell["cell_type"] == "code")
            visible = re.sub(r'^\s+"[A-Za-z0-9+/=]+"$', "", code, flags=re.M)
            self.assertNotRegex(visible, r"^\s*[%!]", path.name)
            self.assertNotRegex(visible, r"(?i)SharedAccessKey\s*=\s*\S|client_secret|connection.?string", path.name)
            # no notebook reaches a service, a stream or the network: the lab is a batch that reads and writes its own Lakehouse
            self.assertNotRegex(visible, r"\b(requests|urllib|socket|sempy|eventhub|websocket|notebookutils|mssparkutils|subprocess|pip)\b", path.name)
            self.assertNotRegex(visible, r"while True", path.name)
            self.assertIn("Internal working material", "".join(document["cells"][0]["source"]), path.name)
        thermal = json.loads((ROOT / "fabric" / "notebooks" / "10_thermal_illustration.ipynb").read_text(encoding="utf-8"))
        text = "\n".join("".join(cell["source"]) for cell in thermal["cells"] if "LIBRARY = (" not in "".join(cell["source"]))
        self.assertIn(spec.THERMAL_LABEL, text)
        self.assertIn("from disk, for reading only", text)
        self.assertIn("gate-thermal-", text)
        self.assertRegex(text, r"not field data")

    def test_the_wheel_is_the_library_of_this_repository_and_carries_the_invented_file(self):
        import zipfile
        raw = build_fabric.library_wheel()
        self.assertEqual(raw, build_fabric.library_wheel())                                    # the same sources give the same bytes
        about = json.loads((ROOT / "fabric" / "environment" / "environment.json").read_text(encoding="utf-8"))
        self.assertEqual((ROOT / "fabric" / "environment" / about["wheel"]).read_bytes(), raw)
        self.assertEqual((about["sha256"], about["bytes"], about["displayName"]), (hashlib.sha256(raw).hexdigest(), len(raw), spec.ENVIRONMENT))
        self.assertRegex(about["wheel"], r"^scenario_lab-\d+\.\d+\.\d+-py3-none-any\.whl$")
        archive = zipfile.ZipFile(io.BytesIO(raw))
        names_in = archive.namelist()
        inside = "scenario_lab/_bundle/"
        self.assertIn(inside + "data/fixtures/invented_offline_observations.csv", names_in)
        self.assertNotIn("scenario_lab/telemetry.py", names_in)
        for name in names_in:
            if ".dist-info/" in name:
                continue
            source = ROOT / (name[len(inside):] if name.startswith(inside) else name)
            self.assertEqual(archive.read(name), source.read_bytes().replace(b"\r\n", b"\n"), name)
        self.assertEqual({name for name in names_in if name.endswith(".csv")}, {inside + "data/fixtures/invented_offline_observations.csv"})      # no other data travels
        self.assertEqual({name for name in names_in if name.endswith(".py")}, {f"scenario_lab/{path.name}" for path in (ROOT / "scenario_lab").glob("*.py")})
        self.assertTrue(all(info.compress_type == zipfile.ZIP_STORED and info.date_time == (2026, 1, 1, 0, 0, 0) for info in archive.infolist()))
        info = f"scenario_lab-{about['library_version']}.dist-info/"
        metadata = archive.read(info + "METADATA").decode("utf-8")
        self.assertIn(f"Version: {about['library_version']}\n", metadata)
        self.assertEqual(re.findall(r"^Requires-Dist: (.+)$", metadata, re.M), ["numpy>=1.26"])                 # nothing is fetched for it but what every runtime has
        for row in archive.read(info + "RECORD").decode("utf-8").splitlines():                # every file is listed with its hash, as an installer checks it
            name, hashed, size = row.rsplit(",", 2)
            if name.endswith("/RECORD"):
                continue
            data = archive.read(name)
            self.assertEqual(hashed, "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii"), name)
            self.assertEqual(int(size), len(data))
        self.assertEqual(len(archive.read(info + "RECORD").decode("utf-8").splitlines()), len(names_in))

    def test_the_installed_wheel_is_the_same_build_and_finds_its_own_files(self):
        import subprocess
        import zipfile
        from scenario_lab import bundle
        with tempfile.TemporaryDirectory() as folder:
            zipfile.ZipFile(io.BytesIO(build_fabric.library_wheel())).extractall(folder)
            code = ("import json, scenario_lab; from scenario_lab import bundle, config, thermal; cfg = config.load(); "
                    "print(json.dumps([scenario_lab.__version__, bundle.digest(), str(bundle.root()), cfg.config_hash, thermal.default_path().is_file(), scenario_lab.__file__]))")
            done = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {folder!r}); " + code], capture_output=True, text=True, cwd=folder, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            version, digest, where, config_hash, has_file, origin = json.loads(done.stdout)
            self.assertTrue(origin.startswith(str(Path(folder).resolve())) or origin.startswith(folder), origin)       # the package that ran is the unpacked wheel
            self.assertEqual(digest, bundle.digest())                                         # the same build, whether checked out or installed
            self.assertTrue(where.endswith("_bundle"))                                        # its files are its own, inside the package
            self.assertTrue(has_file)
            from scenario_lab import __version__, config
            self.assertEqual((version, config_hash), (__version__, config.load().config_hash))

    def test_the_notebooks_can_be_read_and_show_their_steps(self):
        from scenario_lab import __version__, bundle
        steps_of = {"01_ingest_casebook": ["reference", "ledger", "profiles", "contracts"], "02_train_evaluate": ["read", "fit", "evaluate", "write"],
                    "03_screen_shortlist": ["read", "screen", "evidence", "write"]}
        for path in sorted((ROOT / "fabric" / "notebooks").glob("*.ipynb")):
            raw = path.read_text(encoding="utf-8")
            document = json.loads(raw)
            self.assertLess(len(raw), 20000, path.name)                                       # a notebook is its own few cells, not a carrier
            self.assertNotRegex(raw, r"[A-Za-z0-9+/=]{200,}", path.name)                     # nothing encoded travels in it
            code = "\n".join("".join(cell["source"]) for cell in document["cells"] if cell["cell_type"] == "code")
            self.assertNotRegex(code, r"b64decode|zipfile|tempfile\.gettempdir|sys\.path|exec\(|compile\(", path.name)
            self.assertIn(f'LIBRARY_VERSION = "{__version__}"', code)
            self.assertIn(f'LIBRARY_DIGEST = "{bundle.digest()}"', code)
            self.assertIn("raise SystemExit", code.split("cfg = config.load()")[0])          # a wrong build stops before anything is read
            self.assertEqual(set(document["metadata"]["dependencies"]), {"lakehouse", "environment"})
            kinds = [cell["cell_type"] for cell in document["cells"]]
            self.assertEqual(kinds[:2], ["markdown", "code"])
            self.assertTrue(all(kinds[place - 1] == "markdown" for place in range(2, len(kinds)) if kinds[place] == "code"), path.name)      # every code cell is introduced
            if path.stem in steps_of:
                called = re.findall(r"^job\.(\w+)\(\)$", code, re.M)
                self.assertEqual(called, steps_of[path.stem], path.name)                      # the job's steps, each once, in the job's order
                self.assertEqual(len(re.findall(r"^## Step \d", "\n".join("".join(cell["source"]) for cell in document["cells"]), re.M)),
                                 len(steps_of[path.stem]) + (1 if path.stem == "02_train_evaluate" else 0))
                self.assertGreaterEqual(code.count("show("), 3, path.name)
        train = json.loads((ROOT / "fabric" / "notebooks" / "02_train_evaluate.ipynb").read_text(encoding="utf-8"))
        text = "\n".join("".join(cell["source"]) for cell in train["cells"])
        for needed in ("job.split_view()", "job.penalty_view()", "job.error_view()", "job.band_view()", "by season", "grouped split", "It is not a solver",
                       'mlflow_mirror = "on"', "tracking.mirror(mlflow, job.tracking_record()", "It is a mirror", spec.MIRROR_FILE):
            self.assertIn(needed, text)
        self.assertLess(text.index("job.write()"), text.index("import mlflow"))               # the mirror comes after the model version is written
        for path in sorted((ROOT / "fabric" / "notebooks").glob("*.ipynb")):
            if path.stem != "02_train_evaluate":
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"import mlflow|mlflow\.", path.name)

    def test_tables_of_the_lakehouse_are_the_data_contracts(self):
        tables = json.loads((ROOT / "fabric" / "lakehouse" / "tables.json").read_text(encoding="utf-8"))["tables"]
        self.assertEqual(set(tables), set(contracts.TABLES))
        sql = (ROOT / "fabric" / "lakehouse" / "create_tables.sql").read_text(encoding="utf-8")
        self.assertEqual(sql.count("CREATE TABLE IF NOT EXISTS"), len(contracts.TABLES))
        self.assertNotRegex(sql, r"(?im)^\s*(drop|delete|truncate|alter|insert|update|merge)\b")       # it creates empty tables and does nothing else
        for name, entry in tables.items():
            self.assertTrue(entry["grain"] and entry["key"] and entry["evidence_class"], name)
            for column in entry["columns"]:
                self.assertNotRegex(column["name"], r"suction|discharge|gauge|kpag|absolute", f"{name}.{column['name']}")
        drop = next(column for column in tables["case_profile_prediction"]["columns"] if column["name"] == "dp_kpa")
        self.assertEqual((drop["unit"], drop["orientation"]), ("kPa", "upstream minus downstream on the directed segment"))
        self.assertIn("Orientation: upstream minus downstream on the directed segment.", sql)
        self.assertIn("Evidence class: ", sql)

    def test_semantic_model_is_direct_lake_and_says_what_it_is_not(self):
        base = ROOT / "fabric" / "powerbi" / "ScenarioLab.SemanticModel" / "definition"
        self.assertIn('Sql.Database("{{SQL_ENDPOINT}}", "{{SQL_DATABASE}}")', (base / "expressions.tmdl").read_text(encoding="utf-8"))
        for name in spec.MODEL_TABLES:
            text = (base / "tables" / f"{name}.tmdl").read_text(encoding="utf-8")
            self.assertIn("mode: directLake", text)
            self.assertIn(f"entityName: {name}", text)
            self.assertIn("Grain: one row for each ", text)
            self.assertIn("Evidence class: ", text)
            self.assertNotRegex(text, r"summarizeBy: (sum|average|min|max|count)")          # nothing is summed by accident
            for column in contracts.table(name).columns:
                self.assertIn(f"\tcolumn {column.name}\n", text)
        everything = "\n".join(path.read_text(encoding="utf-8") for path in (base / "tables").glob("*.tmdl"))
        self.assertIn('measure \'Solver-checked\' = "not performed"', everything)
        self.assertIn('measure \'Engineer-reviewed\' = "not performed"', everything)
        self.assertNotRegex(everything, r"(?i)measure '[^']*saving")
        self.assertIn("not booked savings", everything)
        self.assertIn("Orientation: upstream minus downstream on the directed segment.", everything)
        self.assertNotRegex(everything, r"(?i)\bthermal_")                                  # the illustration is not in the model

    def test_no_profile_row_can_repeat_a_ledger_total(self):
        facts = set(spec.PROFILE_TABLES) | set(spec.COST_TABLES) | {"case_screening", "case_evidence", "study_ranking", "study_summary"}
        for name, source, target in spec.MODEL_RELATIONSHIPS:
            many, one = source.split(".")[0], target.split(".")[0]
            self.assertFalse(many in spec.PROFILE_TABLES and one in spec.COST_TABLES, name)
            self.assertFalse(many in spec.COST_TABLES and one in spec.PROFILE_TABLES, name)
            self.assertNotIn(one, spec.PROFILE_TABLES, name)                                 # nothing hangs off a profile table
            if one in facts:
                self.assertEqual((one, target.split(".")[1]), ("study_ranking", "study_case_id"), name)      # key to key, one row for each study case
            self.assertEqual(contracts.table(one).key, (target.split(".")[1],) if one != "study_ranking" else ("study_id", "plan_id"), name)
        paths: dict = {}
        for _, source, target in spec.MODEL_RELATIONSHIPS:
            paths.setdefault(source.split(".")[0], set()).add(target.split(".")[0])

        def reach(table, seen=()):
            found = []
            for parent in paths.get(table, ()):
                found.append(seen + (table, parent))
                found += reach(parent, seen + (table,))
            return found

        for table in spec.MODEL_TABLES:                                                       # one filter path from any table to any other: no ambiguity
            ends = [path[-1] for path in reach(table)]
            self.assertEqual(len(ends), len(set(ends)), f"{table} reaches a table by two paths")
        for table, rows in spec.MEASURES.items():
            for name, dax, _, _ in rows:
                used = set(re.findall(r"\b([a-z_]+)\[", dax))
                if table in spec.COST_TABLES:
                    self.assertFalse(used & set(spec.PROFILE_TABLES), name)
                if table in spec.PROFILE_TABLES:
                    self.assertFalse(used & set(spec.COST_TABLES), name)
                    self.assertTrue(dax.startswith("IF(HASONEVALUE("), name)               # a profile value needs one study, one plan and one segment
                self.assertFalse("drop_headroom_kpa" in dax and "temperature_headroom_c" in dax, name)       # the two margins are never combined
                self.assertFalse(re.search(r"dp_(band_)?kpa", dax) and "temperature" in dax, name)

    def test_report_binds_by_connection_for_fabric_and_every_visual_has_alt_text(self):
        base = ROOT / "fabric" / "powerbi" / "ScenarioLab.Report"
        template = json.loads((base / "definition-fabric.pbir.template").read_text(encoding="utf-8"))
        self.assertEqual(template["datasetReference"], {"byConnection": {"connectionString": "semanticmodelid={{SEMANTIC_MODEL_ID}}"}})
        pages = json.loads((base / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))["pageOrder"]
        self.assertEqual(pages, ["decision", "scorecard", "cost", "evidence", "model", "run"])
        visuals = sorted((base / "definition" / "pages").rglob("visual.json"))
        self.assertGreater(len(visuals), 30)
        for path in visuals:
            document = json.loads(path.read_text(encoding="utf-8"))
            self.assertRegex(document["name"], r"^[A-Za-z0-9_-]+$")
            body = document["visual"]
            if body["visualType"] == "textbox":
                self.assertIn("not performed", json.dumps(body))
                self.assertIn("Internal working material", json.dumps(body))
            else:
                self.assertIn("altText", body["visualContainerObjects"]["general"][0]["properties"], path.parent.name)
                self.assertTrue(body["visualContainerObjects"]["title"][0]["properties"]["text"])
        text = "\n".join(path.read_text(encoding="utf-8") for path in visuals)
        self.assertIn(views.FINANCE_LINE, text)
        self.assertIn(views.ENGINEERING_LINE, text)
        self.assertEqual((spec.FINANCE_LINE, spec.ENGINEERING_LINE), (views.FINANCE_LINE, views.ENGINEERING_LINE))

    def test_the_engineering_page_is_a_drill_through_with_both_overlays(self):
        base = ROOT / "fabric" / "powerbi" / "ScenarioLab.Report" / "definition" / "pages" / "evidence"
        page = json.loads((base / "page.json").read_text(encoding="utf-8"))
        self.assertEqual(page["pageBinding"]["type"], "Drillthrough")
        filters = {one["name"]: one for one in page["filterConfig"]["filters"]}
        self.assertEqual(sorted(parameter["boundFilter"] for parameter in page["pageBinding"]["parameters"]), sorted(filters))
        self.assertEqual({one["howCreated"] for one in filters.values()}, {"Drillthrough"})
        fields = {(one["field"]["Column"]["Expression"]["SourceRef"]["Entity"], one["field"]["Column"]["Property"]) for one in filters.values()}
        self.assertEqual(fields, {("study", "study_id"), ("plan_candidate", "plan_id")})
        charts = [json.loads(path.read_text(encoding="utf-8"))["visual"] for path in sorted(base.rglob("visual.json"))]
        lines = [chart for chart in charts if chart["visualType"] == "lineChart"]
        self.assertEqual(len(lines), 2)                                                      # one chart for each quantity: never one axis for both
        for chart, unit, other in zip(lines, ("kPa", "degC"), ("degC", "kPa")):
            measures = [projection["nativeQueryRef"] for projection in chart["query"]["queryState"]["Y"]["projections"]]
            self.assertTrue(all(f"({unit})" in name for name in measures), measures)
            self.assertFalse(any(f"({other})" in name for name in measures), measures)
            self.assertTrue(any("band upper" in name for name in measures) and any("band lower" in name for name in measures))
            self.assertTrue(any(name.startswith("Replayed") for name in measures))
            self.assertTrue(any("study" in name for name in measures))
        # the shortlist that is drilled from shows the two fields the page is bound to
        decision = (ROOT / "fabric" / "powerbi" / "ScenarioLab.Report" / "definition" / "pages" / "decision").rglob("visual.json")
        shortlist = next(json.loads(path.read_text(encoding="utf-8")) for path in decision if "Drill through" in path.read_text(encoding="utf-8"))
        shown = {projection["queryRef"] for projection in shortlist["visual"]["query"]["queryState"]["Values"]["projections"]}
        self.assertTrue({"study.study_id", "plan_candidate.plan_id"} <= shown)

    def test_ontology_follows_the_shape_of_the_reference_sample(self):
        base = ROOT / "fabric" / "ontology" / "definition"
        self.assertEqual((base / "database.tmdl").read_text(encoding="utf-8"), "database\n\tcompatibilityLevel: 1000000\n")
        model = (base / "model.tmdl").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^ref entity ", model, re.M)), len(spec.ONTOLOGY_ENTITIES))
        for name, _, table, key, properties in spec.ONTOLOGY_ENTITIES:
            text = (base / "entities" / f"{name}.tmdl").read_text(encoding="utf-8")
            self.assertIn(f"\tbackingTable: {table}\n", text)
            self.assertIn(f"\tkeyProperty: {build_fabric.camel(key)}\n", text)
            self.assertEqual(len(re.findall(r"^\tproperty ", text, re.M)), len(properties))
            table_text = (base / "tables" / f"{table}.tmdl").read_text(encoding="utf-8")
            for annotation in ("ONT_WorkspaceId = {{WORKSPACE_ID}}", "ONT_ItemId = {{LAKEHOUSE_ID}}", "ONT_ItemKind = Lakehouse", "ONT_SqlEndpoint = {{SQL_ENDPOINT}}"):
                self.assertIn(f"annotation {annotation}", table_text)
        relationships = (base / "entityRelationships.tmdl").read_text(encoding="utf-8")
        self.assertIn("\t\ttype: table\n\t\ttable: ref_pump_mix_station\n", relationships)
        self.assertFalse((base / "rules").exists())          # rules are not authored: no proven syntax to write them from
        entities = {entity[0]: entity for entity in spec.ONTOLOGY_ENTITIES}
        self.assertIn("direction", entities["Segment"][4])                                   # a segment is directed
        for needed in ("StudyCriterion", "StudyFunction", "LedgerCost", "FileContract", "ImportUnknown"):
            self.assertIn(needed, entities)
        ends = {(name, source, target) for name, source, target, _ in spec.ONTOLOGY_ENTITY_RELATIONSHIPS}
        for needed in (("leavesStation", "Segment", "Station"), ("reachesStation", "Segment", "Station"), ("appliesOn", "StudyCriterion", "Segment"),
                       ("hasLeastDropHeadroomOn", "ScreeningResult", "Segment"), ("hasLeastTemperatureHeadroomOn", "ScreeningResult", "Segment"),
                       ("isLedgerCostOf", "LedgerCost", "StudyCandidate"), ("isUnknownAbout", "ImportUnknown", "FileContract")):
            self.assertIn(needed, ends)
        everything = "\n".join(path.read_text(encoding="utf-8") for path in base.rglob("*.tmdl"))
        self.assertNotRegex(everything, r"(?i)thermal_|suction|discharge|kpag")

    def test_agent_is_read_only_and_never_promises(self):
        text = (ROOT / "fabric" / "data-agent" / "instructions.md").read_text(encoding="utf-8")
        for phrase in ("No status authorizes an operation", "not performed", "Never call them savings", "You read data", "FILTER after MATCH",
                       "no absolute or gauge pressure", "Never add them", "not a human review, a signoff or an operating recommendation",
                       "A band reaching a study edge is a reason\n  for review, not a clearance to operate", "Never estimate a time for work that people do",
                       "every row of import_unknown is \"unknown\"", "internal working material"):
            self.assertIn(phrase, " ".join(text.split()) if "\n" not in phrase else text, phrase)
        self.assertEqual(set(spec.AGENT_TABLES) - set(spec.MODEL_TABLES), set())
        self.assertFalse([name for name in spec.AGENT_TABLES if name.startswith("thermal")])
        bank = json.loads((ROOT / "fabric" / "data-agent" / "question-bank.json").read_text(encoding="utf-8"))
        self.assertEqual(len(bank), len(spec.QUESTION_BANK))
        self.assertTrue(any(row["grounding"] == "ontology" for row in bank))
        self.assertIn("decline", bank[-1]["expected"])
        declined = [row for row in bank if re.search(r"decline|must not|Not measured|Unknown", row["expected"])]
        self.assertGreaterEqual(len(declined), 5)                     # absolute pressure, timing of people, permission, savings, safe to run
        agent = json.loads((ROOT / "fabric" / "data-agent" / "agent.json").read_text(encoding="utf-8"))
        self.assertTrue(agent["read_only"])
        self.assertFalse(agent["executed"])
        self.assertNotIn("endpoint_pattern", json.dumps(agent))        # no way in for an outside agent is written down
        self.assertNotIn("http", json.dumps(agent))

    def test_the_event_templates_are_disabled_and_stay_inert(self):
        folder = ROOT / "fabric" / "realtime"
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["README.md", "event-schema.example.json", "eventhouse.template.kql", "eventstream.template.json"])
        kql = (folder / "eventhouse.template.kql").read_text(encoding="utf-8")
        self.assertTrue(all(row.lstrip().startswith("//") for row in kql.splitlines() if row.strip()))       # every command is commented out
        self.assertIn('"IsEnabled": false', kql)
        self.assertIn("DO NOT CONNECT A SOURCE", kql)
        self.assertNotRegex(kql, r"(?i)\.(drop|clear|purge|delete)\b")
        stream = json.loads((folder / "eventstream.template.json").read_text(encoding="utf-8"))
        self.assertIs(stream["enabled"], False)
        self.assertIs(stream["deployed_by_the_runner"], False)
        self.assertEqual((stream["definition"]["sources"], stream["definition"]["streams"]), ([], []))
        self.assertEqual([one["inputNodes"] for one in stream["definition"]["destinations"]], [[]])        # the mapping is there, and nothing feeds it
        self.assertEqual(stream["definition"]["destinations"][0]["properties"]["itemId"], "{{KQL_DATABASE_ID}}")      # nothing fills it in
        schema = json.loads((folder / "event-schema.example.json").read_text(encoding="utf-8"))
        self.assertIn("invented", schema["schema"])
        self.assertEqual(schema["event"]["data"]["dpOrientation"], "upstream_minus_downstream")
        self.assertNotRegex(json.dumps(schema["event"]), r"(?i)suction|discharge|gauge|kpag|planId")
        readme = (folder / "README.md").read_text(encoding="utf-8")
        for phrase in ("No stream is needed for the workshop", "Do not connect a source", "no step and no option"):
            self.assertIn(phrase, readme)
        # a template that somebody switched on is a problem of the package
        root = copy_of_repository()
        try:
            target = root / "fabric" / "realtime" / "eventhouse.template.kql"
            target.write_text(target.read_text(encoding="utf-8").replace("// .create-merge table SegmentReadingRaw", ".create-merge table SegmentReadingRaw"), encoding="utf-8")
            self.assertTrue(any("not commented out" in row for row in package.problems(root)))
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)
        self.assertEqual(package._template("realtime/eventstream.template.json", json.dumps({**stream, "enabled": True})),
                         ["fabric/realtime/eventstream.template.json is no longer a disabled template without a source"])

    def test_manifest_lists_every_item_the_runner_can_create(self):
        manifest = json.loads((ROOT / "fabric" / "manifest.json").read_text(encoding="utf-8"))
        kinds = {(one["type"], one["displayName"]) for one in manifest["items"]}
        self.assertIn(("Lakehouse", spec.LAKEHOUSE), kinds)
        self.assertEqual(sum(1 for one in manifest["items"] if one["preview"]), 3)
        self.assertIn("deletes nothing", manifest["reset"])
        self.assertEqual(manifest["state_of_evidence"], "Authored and checked offline. Cloud installation and verification: not executed.")
        self.assertFalse({"Eventhouse", "Eventstream", "KQLDatabase", "KQLQueryset", "Reflex"} & {one["type"] for one in manifest["items"]})
        self.assertEqual(manifest["templates_not_deployed"], sorted(path for path in manifest["files"] if path.startswith("realtime/")))
        self.assertEqual(len(manifest["templates_not_deployed"]), 4)
        self.assertIn("Internal working material", manifest["internal"])
        self.assertEqual({one["phase"] for one in manifest["items"]}, {"core", "report", "iq", "thermal"})
        parameters = json.loads((ROOT / "fabric" / "parameters.template.json").read_text(encoding="utf-8"))
        self.assertEqual([one["option"] for one in parameters["options_given_on_the_command_line"]][-1], "--enable-thermal-illustration")


class Rehearsal(unittest.TestCase):
    """One repository copy for the class; the tests are numbered because each continues the deployment of the one before."""

    @classmethod
    def setUpClass(cls):
        cls.root = copy_of_repository()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root.parent, ignore_errors=True)

    def world(self) -> dict:
        suffix = (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip()
        return json.loads((self.root / ".deploy" / suffix / "offline-world.json").read_text(encoding="utf-8"))

    def test_1_nothing_without_a_deployment_or_an_approval(self):
        code, text = run(self.root, "plan", "--offline")
        self.assertEqual(code, core.EXIT_REFUSED)
        self.assertTrue(text.strip().endswith("python tools/deploy.py plan --new --capacity NAME --offline"))
        code, text = run(self.root, "plan", "--new", "--offline")
        self.assertEqual(code, core.EXIT_OK, text)
        self.assertIn("OFFLINE REHEARSAL", text)
        self.assertRegex(text.strip().splitlines()[-1], r"^python tools/deploy.py apply --approve [0-9a-f]{12} --offline$")
        type(self).first = digest_of(text)
        self.assertEqual(run(self.root, "apply", "--offline")[0], core.EXIT_REFUSED)
        self.assertEqual(run(self.root, "apply", "--approve", "DIGEST", "--offline")[0], core.EXIT_REFUSED)
        code, text = run(self.root, "apply", "--approve", "0" * 12, "--offline")
        self.assertEqual(code, core.EXIT_REFUSED)
        self.assertIn("Nothing was changed", text)
        self.assertEqual(self.world()["workspaces"], []) if (self.root / ".deploy" / (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip() / "offline-world.json").exists() else None

    def test_2_an_approval_covers_the_options_it_was_given_with(self):
        code, text = run(self.root, "apply", "--approve", self.first, "--offline", "--allow-preview", "ontology")
        self.assertEqual(code, core.EXIT_REFUSED)
        self.assertIn("the options allowed", text)

    def test_3_core_and_report(self):
        code, text = run(self.root, "apply", "--approve", self.first, "--offline")
        self.assertEqual(code, core.EXIT_OK, text)
        self.assertIn("demo-ready", text)
        self.assertIn("REHEARSAL", text)
        self.assertIn("notebook 90 passed", text)
        self.assertTrue(text.strip().endswith("python tools/deploy.py status --offline"))
        world = self.world()
        kinds = sorted(one["type"] for one in next(iter(world["items"].values())))
        self.assertEqual(kinds, sorted(["Lakehouse", "SQLEndpoint", "Environment", "Notebook", "Notebook", "Notebook", "Notebook", "DataPipeline", "MLExperiment",
                                        "MLModel", "SemanticModel", "Report"]))
        for needed in ("done     p1.environment", "is published", "done     p2.sql-sync", f"lists the {len(spec.MODEL_TABLES)} tables", "done     p2.model-refresh",
                       "refreshed once", "MLflow mirror: recorded"):
            self.assertIn(needed, text)
        self.assertLess(text.index("done     p1.environment"), text.index("running  p1.notebooks"))       # the library is there before a notebook is attached to it
        self.assertLess(text.index("done     p2.sql-sync"), text.index("running  p2.semantic-model"))     # the endpoint lists the tables before the model is made
        self.assertLess(text.index("done     p2.model-refresh"), text.index("running  p2.report"))
        suffix = (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip()
        folder = self.root / ".deploy" / suffix
        about = json.loads((self.root / "fabric" / "environment" / "environment.json").read_text(encoding="utf-8"))
        sent = list((folder / "offline-environment").rglob("*.whl"))
        self.assertEqual([hashlib.sha256(path.read_bytes()).hexdigest() for path in sent], [about["sha256"]])     # what was published is the package's wheel, byte for byte
        told = json.loads((folder / "offline-lakehouse" / "mlflow-stand-in.json").read_text(encoding="utf-8"))
        self.assertEqual((told["experiment"], [one["name"] for one in told["registered"]]), (spec.MLFLOW_EXPERIMENT, [f"{spec.MLFLOW_MODEL_PREFIX}-L-01"]))
        mirror = json.loads((folder / "offline-lakehouse" / "Files" / "scenario_lab" / spec.MIRROR_FILE).read_text(encoding="utf-8"))
        self.assertEqual(mirror["state"], "recorded")
        self.assertEqual(len(world["refreshes"]), 1)
        notebook = next(one for one in next(iter(world["items"].values())) if one["type"] == "Notebook")
        bound = json.loads(notebook["definition"]["notebook-content.ipynb"])["metadata"]["dependencies"]
        self.assertEqual(world["environments"][bound["environment"]["environmentId"]]["published"], {about["wheel"]: about["sha256"]})
        code, text = run(self.root, "apply", "--approve", self.first, "--offline")            # a second apply looks, and does nothing
        self.assertEqual(code, core.EXIT_OK)
        self.assertNotIn("running ", text)

    def test_4_previews_wait_for_tenant_settings_and_the_illustration_is_checked_for_its_label(self):
        code, text = run(self.root, "plan", "--offline", *PREVIEWS)
        self.assertEqual(code, core.EXIT_OK)
        self.assertIn("Phase 4: optional thermal illustration", text)
        plan = digest_of(text)
        self.assertNotEqual(plan, self.first)
        code, text = run(self.root, "apply", "--approve", plan, "--offline", *PREVIEWS)
        self.assertEqual(code, core.EXIT_BLOCKED)
        self.assertIn("The runner does not read or change tenant settings", text)
        self.assertTrue(text.strip().endswith("--confirm p3.tenant-settings"))
        code, text = run(self.root, "apply", "--approve", plan, "--offline", *PREVIEWS, "--confirm", "p3.tenant-settings")
        self.assertEqual(code, core.EXIT_OK, text)
        self.assertIn("grounded on the semantic model and the ontology", text)
        self.assertIn("notebook 10 passed", text)
        self.assertIn("every row carries the label", text)
        world = self.world()
        entries = next(iter(world["items"].values()))
        by_kind = {one["type"]: one for one in entries}
        self.assertFalse({"Eventhouse", "Eventstream", "KQLDatabase"} & set(by_kind))        # no stream and no source, with every option on
        self.assertEqual(sorted(one["displayName"] for one in entries if one["type"] == "Notebook"), sorted(spec.NOTEBOOKS))
        self.assertEqual(sorted(one["displayName"] for one in entries if one["type"] == "DataPipeline"), sorted(spec.PIPELINES))
        agent = world["agents"][by_kind["DataAgent"]["id"]]
        self.assertTrue(agent["published"])
        self.assertEqual(sum(1 for chosen in agent["selected"].values() if chosen), len(spec.AGENT_TABLES))
        ontology = by_kind["Ontology"]["definition"]
        self.assertEqual(len([name for name in ontology if name.startswith("entities/")]), len(spec.ONTOLOGY_ENTITIES))
        self.assertNotIn("{{", json.dumps(ontology))
        suffix = (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip()
        lake = self.root / ".deploy" / suffix / "offline-lakehouse"
        gates = sorted((lake / "Files" / "scenario_lab" / "deployment").glob("gate-thermal-thermal-*.json"))
        self.assertEqual(len(gates), 1)
        gate = json.loads(gates[0].read_text(encoding="utf-8"))
        self.assertEqual((gate["passed"], gate["every_row_labelled"], gate["row_label"], gate["expected_measures_apply"]), (True, True, spec.THERMAL_LABEL, True))
        staged = lake / "Files" / "scenario_lab" / "thermal" / "invented_offline_observations.csv"
        self.assertEqual(staged.read_bytes().replace(b"\r\n", b"\n"), (ROOT / "data" / "fixtures" / "invented_offline_observations.csv").read_bytes().replace(b"\r\n", b"\n"))
        self.assertEqual(sorted(path.stem for path in (lake / "Tables").glob("thermal_*")), sorted(contracts.TABLES[name].name for name in contracts.TABLES if name.startswith("thermal_")))

    def test_5_state_holds_no_secret_and_reset_removes_nothing(self):
        suffix = (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip()
        checked = 0
        for path in (self.root / ".deploy" / suffix).rglob("*"):
            if path.is_file() and path.suffix in (".json", ".env") and path.name != "offline-world.json" and "offline-lakehouse" not in path.parts:
                found = re.search(r"SharedAccessKey=|Bearer [A-Za-z0-9]|offline-rehearsal-no-token|eyJ[A-Za-z0-9_-]{20,}\.", path.read_text(encoding="utf-8"))
                self.assertIsNone(found, f"{path.name} holds something that looks like a secret")       # the name only: never the content
                checked += 1
        self.assertGreaterEqual(checked, 3)
        before = len(next(iter(self.world()["items"].values())))
        code, text = run(self.root, "reset-preview", "--offline")
        self.assertEqual(code, core.EXIT_OK)
        self.assertIn("The runner removes nothing", text)
        self.assertIn("made by Fabric beside one of the package's items", text)
        self.assertEqual(len(next(iter(self.world()["items"].values()))), before)
        code, text = run(self.root, "status", "--offline")
        self.assertIn("the cloud was not asked", text)

    def test_6_a_package_that_was_changed_by_hand_goes_nowhere(self):
        code, text = run(self.root, "plan", "--offline")
        old = digest_of(text)
        notebook = self.root / "fabric" / "notebooks" / "90_verify_install.ipynb"
        notebook.write_text(notebook.read_text(encoding="utf-8").replace("Result written to", "Result is written to"))
        code, text = run(self.root, "apply", "--approve", old, "--offline")
        self.assertEqual(code, core.EXIT_BLOCKED)                      # the first step of every apply looks at the package before anything else
        self.assertIn("differs from what the build writes", text)
        self.assertNotIn("running ", text)
        code, text = run(self.root, "plan", "--offline")
        self.assertEqual(code, core.EXIT_BLOCKED)                      # the package no longer matches the build: nothing goes to a workspace
        self.assertIn("differs from what the build writes", text)

    def test_7_a_foreign_deployment_and_a_rehearsal_are_never_mixed_up(self):
        suffix = (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip()
        self.assertEqual(run(self.root, "plan")[0], core.EXIT_REFUSED)                       # a rehearsal is not continued as a deployment
        env = self.root / ".deploy" / suffix / "demo.env"
        env.write_text(env.read_text(encoding="utf-8").replace(names.REPOSITORY, "fabric-windfarm-digital-twin-v3"))
        code, text = run(self.root, "plan", "--offline")
        self.assertEqual(code, core.EXIT_REFUSED)
        self.assertIn("continues only what it started", text)


class NewSteps(unittest.TestCase):
    """The environment, the sync of the SQL analytics endpoint and the refresh of the semantic model, when they go wrong."""

    def setUp(self):
        self.root = copy_of_repository()

    def tearDown(self):
        shutil.rmtree(self.root.parent, ignore_errors=True)

    def folder(self) -> Path:
        return self.root / ".deploy" / (self.root / ".deploy" / "current").read_text(encoding="utf-8").strip()

    def world(self, **faults) -> dict:
        path = self.folder() / "offline-world.json"
        world = json.loads(path.read_text(encoding="utf-8"))
        if faults:
            world["faults"] = {key: value for key, value in faults.items() if value}
            path.write_text(json.dumps(world), encoding="utf-8")
        return world

    def test_a_publish_that_fails_is_said_and_a_foreign_build_of_the_library_blocks(self):
        plan = digest_of(run(self.root, "plan", "--new", "--offline", "--up-to", "core")[1])
        self.world(publish_state="Failed")
        code, text = run(self.root, "apply", "--approve", plan, "--offline", "--up-to", "core")
        self.assertEqual(code, core.EXIT_FAILED, text)
        self.assertIn(f"the publish of {spec.ENVIRONMENT} ended as Failed", text)
        world = self.world()
        self.assertFalse([one for one in next(iter(world["items"].values())) if one["type"] == "Notebook"])       # no notebook is attached to an environment without the library
        self.assertFalse(world["jobs"])
        self.world(publish_state="")
        code, text = run(self.root, "apply", "--approve", plan, "--offline", "--up-to", "core")
        self.assertEqual(code, core.EXIT_OK, text)
        self.assertIn("demo-ready", text)
        self.assertEqual(sum(1 for one in next(iter(self.world()["items"].values())) if one["type"] == "Environment"), 1)     # the same environment, published again; none was added
        world = self.world()
        held = next(iter(world["environments"].values()))
        about_wheel = json.loads((self.root / "fabric" / "environment" / "environment.json").read_text(encoding="utf-8"))["wheel"]
        self.assertEqual(list(held["published"]), [about_wheel])
        held["published"]["scenario_lab-9.9.9-py3-none-any.whl"] = "0" * 64
        (self.folder() / "offline-world.json").write_text(json.dumps(world), encoding="utf-8")
        code, text = run(self.root, "plan", "--offline", "--up-to", "core")
        self.assertIn("p1.environment   BLOCKED", text)
        self.assertIn("scenario_lab-9.9.9-py3-none-any.whl, a build of the library that is not this package's", text)
        self.assertIn("The runner removes nothing", text)
        jobs_before = sum(len(runs) for runs in self.world()["jobs"].values())
        code, text = run(self.root, "apply", "--approve", digest_of(text), "--offline", "--up-to", "core")
        self.assertEqual(code, core.EXIT_BLOCKED, text)                                       # and nothing is attached to it or run on it meanwhile
        self.assertNotIn("running  p1.notebooks", text)
        self.assertEqual(sum(len(runs) for runs in self.world()["jobs"].values()), jobs_before)
        self.assertEqual(sorted(next(iter(self.world()["environments"].values()))["published"]), sorted([about_wheel, "scenario_lab-9.9.9-py3-none-any.whl"]))

    def test_a_table_the_endpoint_cannot_sync_and_a_refresh_that_fails_stop_before_the_report(self):
        plan = digest_of(run(self.root, "plan", "--new", "--offline", "--up-to", "report")[1])
        self.world(sql_sync_failure="case_screening")
        code, text = run(self.root, "apply", "--approve", plan, "--offline", "--up-to", "report")
        self.assertEqual(code, core.EXIT_BLOCKED, text)
        self.assertIn("could not sync 1 tables: case_screening: DeltaTableNotFound", text)
        self.assertFalse([one for one in next(iter(self.world()["items"].values())) if one["type"] in ("SemanticModel", "Report")])     # no model over tables the endpoint lacks
        self.world(sql_sync_missing="case_screening")
        code, text = run(self.root, "apply", "--approve", plan, "--offline", "--up-to", "report")
        self.assertEqual(code, core.EXIT_RUNNING, text)
        self.assertIn(f"does not list 1 of the {len(spec.MODEL_TABLES)} tables yet: case_screening", text)
        self.world(refresh_status="Failed")
        code, text = run(self.root, "apply", "--approve", plan, "--offline", "--up-to", "report")
        self.assertEqual(code, core.EXIT_BLOCKED, text)
        self.assertIn("done     p2.sql-sync", text)
        self.assertIn(f"The refresh of {spec.SEMANTIC_MODEL} ended as Failed", text)
        self.assertIn("--confirm p2.model-refresh", text)
        self.assertFalse([one for one in next(iter(self.world()["items"].values())) if one["type"] == "Report"])
        self.world(refresh_status="")
        code, text = run(self.root, "apply", "--approve", plan, "--offline", "--up-to", "report")
        self.assertEqual(code, core.EXIT_OK, text)
        self.assertIn("demo-ready", text)
        self.assertEqual([one["status"] for one in next(iter(self.world()["refreshes"].values()))], ["Failed", "Completed"])       # one refresh for each ask, none doubled
        self.assertEqual(sum(len(runs) for runs in self.world()["jobs"].values()), 2)         # the batch and notebook 90 ran once each through all of this

    def test_a_notebook_without_its_environment_says_so_itself(self):
        from deployer import offline_notebook
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); import offline_notebook; from pathlib import Path; "
                "offline_notebook.run(Path(sys.argv[2]), Path(sys.argv[3]), {})")
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "tools" / "deployer"), str(ROOT / "fabric" / "notebooks" / "01_ingest_casebook.ipynb"), folder],
                                  capture_output=True, text=True, cwd=folder, timeout=120)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(f"Attach this notebook to the environment {spec.ENVIRONMENT}", done.stderr)
            self.assertFalse(list(Path(folder).rglob("*.pickle")))                            # nothing was written
        self.assertTrue(offline_notebook.__doc__)


class Journal(unittest.TestCase):
    def test_a_run_that_may_have_started_is_never_started_twice(self):
        root = copy_of_repository()
        try:
            code, text = run(root, "plan", "--new", "--offline", "--up-to", "core")
            plan = digest_of(text)
            suffix = (root / ".deploy" / "current").read_text(encoding="utf-8").strip()
            state_path = root / ".deploy" / suffix / "state.json"
            state = core.State(state_path)
            state.set_pending("p1.run", "job", {"intent": "run", "item": spec.BATCH_PIPELINE, "at": "2026-12-01T00:00:00Z"})
            code, text = run(root, "apply", "--approve", plan, "--offline", "--up-to", "core")
            self.assertEqual(code, core.EXIT_BLOCKED)
            self.assertIn("--adopt-job p1.run=ID", text)
            self.assertIn("--resubmit p1.run", text)
            world = json.loads((root / ".deploy" / suffix / "offline-world.json").read_text(encoding="utf-8"))
            self.assertEqual(sum(len(runs) for runs in world["jobs"].values()), 0)           # no job was started while that was unknown
            code, text = run(root, "apply", "--approve", plan, "--offline", "--up-to", "core", "--resubmit", "p1.run")
            self.assertEqual(code, core.EXIT_OK, text)
            self.assertIn("demo-ready", text)
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)


class StandIn(unittest.TestCase):
    """The stand-in refuses what Fabric is known to refuse, so that a rehearsal can fail for the right reasons."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="scenario-lab-world-"))
        self.world = offline.World(self.folder)
        self.fabric = offline.OfflineFabric(self.world)
        self.ws = self.fabric.call("POST", "workspaces", {"displayName": "w", "capacityId": self.world.data["capacities"][0]["id"]})[2]["id"]
        self.fabric.call("POST", f"workspaces/{self.ws}/lakehouses", {"displayName": spec.LAKEHOUSE})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def item(self, kind):
        return next(one for one in self.fabric.listing(f"workspaces/{self.ws}/items") if one["type"] == kind)

    def test_the_stand_in_has_no_eventhouse_no_eventstream_and_no_shortcut(self):
        template = (ROOT / "fabric" / "realtime" / "eventstream.template.json").read_text(encoding="utf-8")
        for collection, body in (("eventhouses", {"displayName": "x"}), ("kqlDatabases", {"displayName": "x"}),
                                 ("eventstreams", {"displayName": "x", "definition": {"parts": [steps.part("eventstream.json", template)]}})):
            with self.assertRaises(cloud.CloudError) as refused:
                self.fabric.call("POST", f"workspaces/{self.ws}/{collection}", body)
            self.assertEqual(refused.exception.status, 404, collection)
        with self.assertRaises(cloud.CloudError):
            self.fabric.call("POST", f"workspaces/{self.ws}/items/{self.item('Lakehouse')['id']}/shortcuts", {"name": "x", "path": "Tables", "target": {}})
        self.assertEqual({one["type"] for one in self.fabric.listing(f"workspaces/{self.ws}/items")}, {"Lakehouse", "SQLEndpoint"})

    def test_a_definition_with_an_unfilled_marker_or_a_path_reference_is_refused(self):
        with self.assertRaises(cloud.CloudError):
            self.fabric.call("POST", f"workspaces/{self.ws}/notebooks", {"displayName": "n", "definition": {"parts": [steps.part("notebook-content.ipynb", '{"x": "{{LAKEHOUSE_ID}}"}')]}})
        with self.assertRaises(cloud.CloudError):
            steps.filled("a {{WORKSPACE_ID}} b {{OTHER}}", {"WORKSPACE_ID": "1"}, "a file")
        base = ROOT / "fabric" / "powerbi" / "ScenarioLab.Report"
        parts = [steps.part("definition.pbir", (base / "definition.pbir").read_text(encoding="utf-8"))] + [steps.part(path.relative_to(base).as_posix(), path.read_text(encoding="utf-8"))
                                                                                           for path in sorted((base / "definition").rglob("*.json"))]
        with self.assertRaises(cloud.CloudError) as refused:
            self.fabric.call("POST", f"workspaces/{self.ws}/reports", {"displayName": "r", "definition": {"parts": parts}})
        self.assertIn("byPath", str(refused.exception))

    def test_an_environment_takes_a_file_publishes_on_the_release_contract_and_lists_what_it_published(self):
        env = self.fabric.call("POST", f"workspaces/{self.ws}/environments", {"displayName": spec.ENVIRONMENT})[2]["id"]
        base = f"workspaces/{self.ws}/environments/{env}"
        self.assertEqual(self.fabric.get(base)["properties"]["publishDetails"]["state"], "Success")       # the stand-in's choice: the state alone must prove nothing to the runner
        with self.assertRaises(offline.Refusal) as nothing:
            self.fabric.get(f"{base}/libraries?beta=false")
        self.assertEqual(nothing.exception.status, 404)
        with self.assertRaises(offline.Refusal):
            self.fabric.call("POST", f"{base}/staging/libraries/lib.whl", {"file": "not a file"})         # a JSON body is not a library
        with self.assertRaises(offline.Refusal):
            self.fabric.call("POST", f"{base}/staging/libraries/lib.exe", raw=b"MZ")
        self.assertEqual(self.fabric.call("POST", f"{base}/staging/libraries/lib-1.0-py3-none-any.whl", raw=b"PK-not-really")[0], 200)
        with self.assertRaises(offline.Refusal):
            self.fabric.call("POST", f"{base}/staging/publish")                               # the contract must be named
        status, headers, _ = self.fabric.call("POST", f"{base}/staging/publish?beta=false")
        self.assertEqual(status, 202)
        self.assertIn("/operations/", headers["Location"])
        self.assertEqual(self.fabric.get(f"{base}/libraries?beta=false"), {"customLibraries": {"wheelFiles": ["lib-1.0-py3-none-any.whl"]}})

    def test_a_notebook_must_be_attached_to_an_environment_of_its_workspace(self):
        house = self.item("Lakehouse")
        document = json.loads((ROOT / "fabric" / "notebooks" / "01_ingest_casebook.ipynb").read_text(encoding="utf-8"))
        document["metadata"]["dependencies"] = {"lakehouse": {"default_lakehouse": house["id"], "default_lakehouse_name": spec.LAKEHOUSE,
                                                              "default_lakehouse_workspace_id": self.ws}, "environment": {}}
        with self.assertRaisesRegex(offline.Refusal, "not attached to an environment"):
            self.fabric.call("POST", f"workspaces/{self.ws}/notebooks", {"displayName": "n", "definition": {"format": "ipynb", "parts": [steps.part("notebook-content.ipynb", json.dumps(document))]}})

    def test_an_ontology_is_not_a_data_source_of_an_agent(self):
        ontology = self.fabric.call("POST", f"workspaces/{self.ws}/ontologies", {"displayName": "o"})
        agent = self.fabric.call("POST", f"workspaces/{self.ws}/dataAgents", {"displayName": "a"})[2]
        with self.assertRaises(cloud.CloudError):
            self.fabric.call("POST", f"workspaces/{self.ws}/dataAgents/{agent['id']}/staging/datasources",
                             {"type": "FabricItem", "itemReference": {"referenceType": "ById", "itemId": self.item("Ontology")["id"], "workspaceId": self.ws}})
        self.assertEqual(ontology[0], 202)


class Engine(unittest.TestCase):
    def test_redaction(self):
        redact = core.Redactor()
        redact.learn("a-token-the-cli-gave")
        text = redact("Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345 a-token-the-cli-gave Endpoint=sb://x.servicebus.windows.net/;SharedAccessKey=abc123def456= "
                      "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk")
        for secret in ("abcdefghijklmnopqrstuvwxyz012345", "a-token-the-cli-gave", "abc123def456", "eyJhbGciOiJIUzI1NiJ9", "x.servicebus"):
            self.assertNotIn(secret, text)

    def test_a_token_from_the_cli_is_learned_before_it_can_be_shown(self):
        redact = core.Redactor()

        def fake(argv, **_):
            return subprocess.CompletedProcess(argv, 0, stdout="secret-token-0123456789\n", stderr="")

        self.assertEqual(cloud.Az(redact, run=fake).token("https://api.fabric.microsoft.com"), "secret-token-0123456789")
        self.assertNotIn("secret-token-0123456789", redact("the token is secret-token-0123456789"))

    def test_a_long_running_address_stays_on_the_api(self):
        api = "https://api.fabric.microsoft.com/v1"
        self.assertEqual(cloud.api_address(api, "https://wabi-us-central-b-primary-redirect.analysis.windows.net/v1/operations/abc"), f"{api}/operations/abc")
        self.assertEqual(cloud.api_address(api, f"{api}/workspaces/w/items/i/jobs/instances/j"), f"{api}/workspaces/w/items/i/jobs/instances/j")
        with self.assertRaises(cloud.CloudError):
            cloud.api_address(api, "https://example.org/v1/anything")
        with self.assertRaises(cloud.CloudError):
            cloud.Fabric(offline.OfflineAz(), "http://api.fabric.microsoft.com/v1")

    def test_the_runner_has_no_way_to_delete_and_no_way_to_change_a_tenant_or_a_capacity(self):
        sources = {path.name: path.read_text(encoding="utf-8") for path in (ROOT / "tools" / "deployer").glob("*.py")}
        for name, text in sources.items():
            self.assertNotRegex(text, r'\.call\(\s*"DELETE"', name)
            self.assertNotRegex(text, r"(?i)admin/tenantsettings|Microsoft\.Fabric/capacities|capacities/[^\"']*/(suspend|resume)", name)
            if name != "cloud.py":
                self.assertNotRegex(text, r"\burllib\.request\b", name)
        deleting = [name for name, text in sources.items() if re.search(r"--method delete", text)]
        self.assertEqual(deleting, ["cli.py"])                        # one line that reset-preview prints for a person to run
        self.assertNotRegex(sources["cli.py"], r"subprocess")

    def test_the_runner_has_no_step_and_no_option_for_a_stream_or_a_source(self):
        sources = {path.name: path.read_text(encoding="utf-8") for path in (ROOT / "tools" / "deployer").glob("*.py")}
        sources["read_item_definition.py"] = (ROOT / "tools" / "read_item_definition.py").read_text(encoding="utf-8")
        for name, text in sources.items():
            self.assertNotRegex(text, r"eventhouses|eventstreams|kqlDatabases|kqlQuerysets|/v1/rest/(mgmt|query)|\bkusto\b|\bKusto\b|shortcuts|customEndpoint|CustomEndpoint", name)
            self.assertNotRegex(text, r"spec\.(EVENT|REALTIME|KQL)", name)
            if name != "package.py":
                self.assertNotIn("realtime/", name and text, name)                          # only the package check reads the templates, to keep them inert
        for name in ("EVENTHOUSE", "EVENTSTREAM", "PLAYBACK_PIPELINE", "PINS"):
            self.assertFalse(hasattr(spec, name), name)
        for option in ("--enable-realtime-playback", "--enable-eventstream", "--connect-source"):
            with self.assertRaises(SystemExit):
                with open(os.devnull, "w") as quiet:
                    stderr, sys.stderr = sys.stderr, quiet
                    try:
                        cli.parser().parse_args(["plan", option])
                    finally:
                        sys.stderr = stderr
        ctx_steps = [step_id for step_id in re.findall(r'Step\("([a-z0-9.-]+)"', sources["steps.py"])]
        self.assertEqual([step_id for step_id in ctx_steps if step_id.startswith("p4.")], ["p4.notebook", "p4.pipeline", "p4.run", "p4.gate", "p4.look"])
        self.assertIn("Internal working material", sources["cli.py"])

    def test_plan_digest_ignores_what_is_done_and_notices_what_changes(self):
        record = {"format": 1, "deployment": "abc", "approvals_and_opt_ins": [], "steps": ["a", "b"], "drift": []}
        self.assertEqual(core.plan_digest(record), core.plan_digest(dict(reversed(list(record.items())))))
        self.assertNotEqual(core.plan_digest(record), core.plan_digest({**record, "approvals_and_opt_ins": ["preview:plan"]}))
        self.assertNotEqual(core.plan_digest(record), core.plan_digest({**record, "drift": ["a"]}))

    def test_the_runner_keeps_no_list_of_regions_and_blocks_no_region(self):
        """Version 2.0.0 blocked the Plan step on a list of regions that had gone stale. Fabric answers for itself."""
        self.assertFalse(hasattr(steps, "PLAN_NOT_IN"))
        source = (ROOT / "tools" / "deployer" / "steps.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?i)southcentralus|eastus2|koreasouth|qatarcentral")
        self.assertNotIn("regions where the Plan item is not available", source)

    def test_one_apply_at_a_time_and_asking_about_a_process_never_ends_it(self):
        folder = Path(tempfile.mkdtemp(prefix="scenario-lab-lock-"))
        path = folder / "apply.lock"
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        try:
            path.write_text(f"{other.pid} 2026-12-16T00:00:00Z\n", encoding="utf-8")
            with self.assertRaises(core.Refused):
                with core.Lock(path):
                    pass
            self.assertTrue(path.exists())                            # a refused apply leaves the other apply's lock where it is
            self.assertIsNone(other.poll())                           # and the other process is still running: it was asked about, not signalled
        finally:
            other.kill()
            other.wait()
        with core.Lock(path):                                         # that process is gone, so its lock holds nothing
            self.assertEqual(int(path.read_text(encoding="utf-8").split()[0]), os.getpid())
        self.assertFalse(path.exists())
        for stale in ("not a lock\n", "0 2026-12-16T00:00:00Z\n", "-1 2026-12-16T00:00:00Z\n", ""):
            path.write_text(stale, encoding="utf-8")
            with core.Lock(path):
                pass
            self.assertFalse(path.exists())
        shutil.rmtree(folder, ignore_errors=True)


class Adapters(unittest.TestCase):
    """The adapters that talk to the real services, driven by stand-ins for the network: no request leaves this computer."""

    class Answer:
        def __init__(self, status, body=None, headers=None):
            self.status, self._body, self.headers = status, body, headers or {}

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return json.dumps(self._body).encode() if self._body is not None else b""

    def client(self, answers: list, tokens: list | None = None):
        import urllib.error
        seen = []
        tokens = tokens or ["token-number-one-0123456789", "token-number-two-0123456789"]

        class Cli:
            subscription = ""
            asked = 0

            def token(self, resource):
                Cli.asked += 1
                return tokens[min(Cli.asked, len(tokens)) - 1]

        def opener(request, timeout=0):
            seen.append((request.get_method(), request.full_url, request.get_header("Authorization"), request.data))
            answer = answers.pop(0)
            if isinstance(answer, tuple):
                code, body, headers = answer
                raise urllib.error.HTTPError(request.full_url, code, "refused", headers, io.BytesIO(json.dumps(body).encode()))
            return answer

        return cloud.Fabric(Cli(), "https://api.fabric.microsoft.com/v1", sleep=lambda seconds: None, opener=opener), seen, Cli

    def test_a_request_carries_the_token_to_the_api_and_follows_a_listing(self):
        fabric, seen, _ = self.client([self.Answer(200, {"value": [{"id": "1"}], "continuationUri": "https://api.fabric.microsoft.com/v1/workspaces?continuationToken=x"}),
                                       self.Answer(200, {"value": [{"id": "2"}]})])
        self.assertEqual([one["id"] for one in fabric.listing("workspaces")], ["1", "2"])
        self.assertEqual(seen[0][:3], ("GET", "https://api.fabric.microsoft.com/v1/workspaces", "Bearer token-number-one-0123456789"))
        self.assertIn("continuationToken=x", seen[1][1])

    def test_too_many_requests_is_waited_out_and_an_expired_token_is_renewed_once(self):
        fabric, seen, cli = self.client([(429, {"errorCode": "RequestBlocked"}, {"Retry-After": "1"}), (401, {"errorCode": "TokenExpired"}, {}),
                                         self.Answer(201, {"id": "made"})])
        status, _, body = fabric.call("POST", "workspaces", {"displayName": "w"})
        self.assertEqual((status, body), (201, {"id": "made"}))
        self.assertEqual(cli.asked, 2)
        self.assertEqual(seen[-1][2], "Bearer token-number-two-0123456789")
        self.assertEqual(json.loads(seen[-1][3]), {"displayName": "w"})

    def test_a_refusal_is_reported_in_words_with_its_request_id(self):
        fabric, _, _ = self.client([(400, {"errorCode": "InvalidDefinition", "message": "The part is wrong.", "requestId": "abc-123"}, {})])
        with self.assertRaises(cloud.CloudError) as refused:
            fabric.call("POST", "workspaces/w/reports", {})
        self.assertEqual((refused.exception.status, refused.exception.code), (400, "InvalidDefinition"))
        self.assertIn("The part is wrong.", str(refused.exception))
        self.assertIn("abc-123", str(refused.exception))

    def test_the_cli_that_is_not_signed_in_blocks_with_what_to_do(self):
        def refuse(argv, **_):
            return subprocess.CompletedProcess(argv, 1, stdout="", stderr="ERROR: Please run 'az login' to setup account.")

        az = cloud.Az(core.Redactor(), run=refuse)
        with self.assertRaises(core.Blocked) as stop:
            az.account()
        self.assertIn("az login", stop.exception.action)
        with self.assertRaises(core.Blocked):
            az.token("https://api.fabric.microsoft.com")

        def missing(argv, **_):
            raise FileNotFoundError("az")

        with self.assertRaises(core.Blocked) as stop:
            cloud.Az(core.Redactor(), run=missing).account()
        self.assertIn("not installed", stop.exception.detail)

    def test_a_file_is_sent_to_fabric_as_it_is(self):
        seen = []

        def opener(request, timeout=0):
            seen.append((request.get_method(), request.full_url, request.get_header("Content-type"), request.data))
            return self.Answer(200)

        fabric = cloud.Fabric(offline.OfflineAz(), "https://api.fabric.microsoft.com/v1", sleep=lambda seconds: None, opener=opener)
        raw = bytes(range(256)) * 4
        self.assertEqual(fabric.call("POST", "workspaces/w/environments/e/staging/libraries/scenario_lab-1.0.0-py3-none-any.whl", raw=raw)[0], 200)
        self.assertEqual(seen, [("POST", "https://api.fabric.microsoft.com/v1/workspaces/w/environments/e/staging/libraries/scenario_lab-1.0.0-py3-none-any.whl",
                                 "application/octet-stream", raw)])
        fabric.call("POST", "workspaces/w/sqlEndpoints/s/refreshMetadata", {})
        self.assertEqual(seen[-1][2:], ("application/json", b"{}"))                           # an empty body is still a JSON body

    def test_power_bi_is_asked_for_one_refresh_and_for_its_history_and_nothing_else(self):
        asked, answers, resources = [], [(202, b""), (200, b'{"value": [{"requestId": "r1", "status": "Unknown"}]}'), (200, b'{"value": []}'), (403, b'{"error": {"code": "Forbidden"}}')], []

        class Cli:
            def token(self, resource):
                resources.append(resource)
                return "token-for-power-bi-0123456789"

        def request(method, url, token, body=None, timeout=0):
            asked.append((method, url, body))
            return answers.pop(0)

        bi = cloud.PowerBI(Cli(), request=request)
        bi.refresh("ws", "model")
        self.assertEqual(asked[-1], ("POST", "https://api.powerbi.com/v1.0/myorg/groups/ws/datasets/model/refreshes", {"notifyOption": "NoNotification"}))
        self.assertEqual(bi.latest("ws", "model"), {"requestId": "r1", "status": "Unknown"})
        self.assertEqual(asked[-1][:2], ("GET", "https://api.powerbi.com/v1.0/myorg/groups/ws/datasets/model/refreshes?$top=1"))
        self.assertEqual(bi.latest("ws", "model"), {})                                        # a model that was never refreshed
        with self.assertRaises(cloud.CloudError) as refused:
            bi.refresh("ws", "model")
        self.assertEqual(refused.exception.status, 403)
        self.assertEqual(set(resources), {cloud.POWERBI_RESOURCE})                            # the Power BI token goes to Power BI, the Fabric token never does
        source = (ROOT / "tools" / "deployer" / "cloud.py").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"self\._request\(", source.split("class PowerBI")[1].split("# ----")[0])), 2)       # two calls, and no third

    def test_onelake_is_asked_as_documented(self):
        asked = []

        def request(method, url, token, body=None, timeout=0):
            asked.append((method, url, body))
            return (200, b'{"passed": true}') if url.endswith(("gate-core-1.json", "gate-thermal-t-1.json")) else (404, b"")

        az = offline.OfflineAz()
        lake = cloud.OneLake(az, request)
        self.assertEqual(lake.read("ws", "lh", spec.GATE_FILE.format(label="core-1")), b'{"passed": true}')
        self.assertEqual(asked[-1][1], "https://onelake.dfs.fabric.microsoft.com/ws/lh/Files/scenario_lab/deployment/gate-core-1.json")
        self.assertEqual(lake.read("ws", "lh", spec.THERMAL_GATE_FILE.format(label="t-1")), b'{"passed": true}')
        self.assertEqual(asked[-1][1], "https://onelake.dfs.fabric.microsoft.com/ws/lh/Files/scenario_lab/deployment/gate-thermal-t-1.json")
        self.assertIsNone(lake.read("ws", "lh", "Files/nothing.json"))
        self.assertEqual({method for method, _, _ in asked}, {"GET"})                        # the runner reads from OneLake and writes nothing to it
        with self.assertRaises(cloud.CloudError):
            cloud.http("GET", "http://onelake.dfs.fabric.microsoft.com/x", "t")
        self.assertFalse(hasattr(cloud, "Kusto"))


class Documents(unittest.TestCase):
    DOCS = ROOT / "docs"
    FINANCE = "This is modeled energy and chemical spend, not booked savings."
    ENGINEERING = "A band reaching a study edge is a reason for review, not a clearance to operate."
    QUESTIONS = ("What must every comparable option deliver, and by when?",
                 "Did price, consumption or both change? Does the plan still qualify?",
                 "Does electricity saved justify extra DRA? Which margin changes?",
                 "Where is agreement weakest, and does it change the shortlist?",
                 "Which cases would a qualified engineer choose for an approved solver check, and why?")

    def read(self, name: str) -> str:
        """A document as one line of text, so that a sentence is found wherever its line breaks fall."""
        return " ".join((self.DOCS / name).read_text(encoding="utf-8").replace(">", " ").split())

    def everything(self) -> dict:
        return {path.name: path.read_text(encoding="utf-8") for path in
                [ROOT / "README.md", ROOT / "THIRD-PARTY-NOTICES.md", ROOT / "data" / "fixtures" / "README.md", *sorted(self.DOCS.glob("*.md"))]}

    def test_every_document_that_is_referred_to_exists(self):
        names = {path.name for path in self.DOCS.glob("*.md")}
        texts = {path: path.read_text(encoding="utf-8") for path in [ROOT / "README.md", *self.DOCS.glob("*.md"), *(ROOT / "tools" / "deployer").glob("*.py"),
                                                                     *(ROOT / "fabric" / "realtime").glob("*.md"), ROOT / "lab.py"]}
        for path, text in texts.items():
            for name in set(re.findall(r"docs/(\d\d-[a-z0-9-]+\.md)", text)):
                self.assertIn(name, names, f"{path.name} refers to docs/{name}")
            for number in set(re.findall(r"`docs/(\d\d)`", text)):
                self.assertTrue(any(name.startswith(number + "-") for name in names), f"{path.name} refers to docs/{number}")
        for needed in ("00-quick-start.md", "01-architecture.md", "02-repo-map.md", "03-local-workshop.md", "04-technical-architecture.md", "05-line-view.md",
                       "10-presenter-script.md", "11-data-dictionary.md",
                       "12-business-brief.md", "15-deployment-runner.md", "20-verification-checklist.md", "21-reset-and-teardown.md",
                       "22-limitations-and-evidence.md", "23-pilot-handoff.md", "24-integration-points-not-verified.md", "25-validation-log.md",
                       "30-manual-core.md", "31-manual-semantic-model-and-report.md", "32-manual-ontology.md", "33-manual-data-agent.md", "34-manual-plan.md",
                       "35-manual-thermal-illustration.md", "37-event-templates-disabled.md"):
            self.assertIn(needed, names)

    def test_the_documents_of_the_retired_playback_are_gone(self):
        names = {path.name for path in self.DOCS.glob("*.md")}
        self.assertFalse({"35-manual-realtime-playback.md", "37-switching-playback-to-a-real-source.md"} & names)
        for name, text in self.everything().items():
            if name != "25-validation-log.md":                         # the log keeps the history of version 1 as it was written
                self.assertNotRegex(text, r"--enable-realtime-playback|21_emit|20_build|notebook 21\b|azure-eventhub", name)

    def test_the_data_dictionary_is_the_contracts(self):
        import build_docs
        self.assertEqual((self.DOCS / "11-data-dictionary.md").read_text(encoding="utf-8"), build_docs.text())

    def test_the_presenter_script_carries_the_story_and_the_two_lines_word_for_word(self):
        script = self.read("10-presenter-script.md")
        for question in self.QUESTIONS:
            self.assertGreaterEqual(script.count(question), 2, question)          # once in the table, once as the heading of its two minutes
        self.assertIn(f'**Finance line:** "{self.FINANCE}"', script)
        self.assertIn(f'**Engineering line:** "{self.ENGINEERING}"', script)
        self.assertEqual(self.FINANCE, spec.FINANCE_LINE)
        self.assertEqual(self.ENGINEERING, spec.ENGINEERING_LINE)
        self.assertEqual((self.FINANCE, self.ENGINEERING), (views.FINANCE_LINE, views.ENGINEERING_LINE))
        for stage in ("0\u20132 min", "2\u20134 min", "4\u20136 min", "6\u20138 min", "8\u201310 min"):
            self.assertIn(stage, script)
        self.assertIn("not a review, not a signoff and not an operating recommendation", script)
        self.assertIn("handoff, not a sale", script)

    def test_the_presenter_script_tells_the_numbers_of_the_expected_measures(self):
        """The script is prose, so its numbers are checked against the measures the package ships with."""
        measures = json.loads((ROOT / "fabric" / "expected-measures.json").read_text(encoding="utf-8"))["measures"]
        studies, model, agreement, rows = measures["studies"], measures["model"], measures["agreement"], measures["rows"]
        summer, tariff, winter, tie = (studies[name] for name in ("S01-SUMMER-BASE", "S02-TARIFF-ONLY", "S04-WINTER-BASE", "S05-NEAR-TIE"))
        script = self.read("10-presenter-script.md")
        said = [
            f"{summer['eligible']} are eligible", f"{summer['rejected']} are rejected", f"{summer['lowest_cost_cu']:,.0f} CU",
            f"{winter['lowest_cost_cu']:,.0f} CU", f"{winter['higher_margin_cost_cu']:,.0f} CU",
            f"costs {winter['higher_margin_cost_cu'] - winter['lowest_cost_cu']:,.0f} CU more",
            f"it gains {winter['margin_gained']}", f"gives up {winter['margin_traded'].split()[0]} degrees of temperature headroom",
            f"beyond the study allowance by {abs(winter['reference_drop_headroom_kpa']):,.0f} kPa",
            f"{tie['lowest_cost_cu']:,.0f}",
            f"its mean error is {model['surrogate|test|dp_kpa']['mae']:.0f} kPa on the segment drop against {model['baseline|test|dp_kpa']['mae']:.0f} for the baseline",
            f"{model['surrogate|test|temperature_c']['mae']:.2f} degrees on temperature against {model['baseline|test|temperature_c']['mae']:.2f}",
            f"Of {agreement['test|eligible']:.0f} held-out cases the screen cleared, none was outside a criterion",
            f"a point prediction alone would have cleared {agreement['test|point prediction alone false-feasible']:.0f} that were",
            f"{rows['study_ranking']} candidates across nine studies; {agreement['study replays|replays requested']:.0f} replays asked for",
            f"{rows['study_ranking'] - agreement['study replays|replays matched']:.0f} screened, {agreement['study replays|replays matched']:.0f} compared with a replay",
        ]
        self.assertEqual(agreement["test|eligible but reference outside a criterion"], 0)
        self.assertEqual(winter["reference_status"], "rejected")
        self.assertIsNone(winter["lowest_vs_reference_cu"])               # no difference against a plan that does not qualify
        self.assertEqual(summer["flagged"], 0)                            # "none is flagged"
        for sentence in said:
            self.assertIn(sentence, script)
        self.assertIn(winter["lowest_cost_plan_id"], self.read("30-manual-core.md"))
        self.assertIn(f"{rows['quality_check']} rows", self.read("30-manual-core.md"))
        self.assertIn(f"{len(rows)} tables", self.read("30-manual-core.md"))
        checklist = self.read("20-verification-checklist.md")
        self.assertIn(f"own {rows['quality_check']} checks pass", checklist)
        self.assertIn(f"{len(rows)} tables read", checklist)

    def test_the_brief_fits_a_page_and_makes_no_promise(self):
        brief = (self.DOCS / "12-business-brief.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(brief.split()), 600)                     # one page
        for needed in ("Not a savings case", "not performed", self.FINANCE, "Can a good summer plan still work in winter?"):
            self.assertIn(needed, " ".join(brief.split()))
        self.assertNotRegex(brief, r"(?i)\bROI\b|will save|guarantee|payback")

    def test_no_document_claims_a_saving_a_return_or_a_faster_signoff(self):
        refusal = re.compile(r"(?i)\b(no|not|never|nothing|none|nor|neither|without|outside|declines?|must not|cannot)\b")
        claim = re.compile(r"(?i)\bsavings?\b|\bROI\b|\bpayback\b|\breturn on\b|\bfaster signoff\b|\bquicker signoff\b")
        for name, text in self.everything().items():
            if name == "25-validation-log.md":
                continue
            for sentence in re.split(r"(?<=[.!?:;|])\s+|\n\s*\n", " ".join(text.split())):
                if claim.search(sentence) and not sentence.rstrip().endswith("?"):
                    self.assertTrue(refusal.search(sentence), f"{name}: {sentence[:160]}")

    def test_no_document_states_an_absolute_or_a_gauge_pressure(self):
        refusal = re.compile(r"(?i)\b(no|not|never|nothing|none|nor|neither|cannot|declines?|must decline|without)\b")
        mention = re.compile(r"(?i)\bgauge\b|\babsolute\b[^.]{0,40}\bpressure\b|\bkPag\b|\bpsig\b|\bsuction pressure\b|\bdischarge pressure\b")
        for name, text in self.everything().items():
            if name in ("25-validation-log.md", "11-data-dictionary.md"):
                continue
            for sentence in re.split(r"(?<=[.!:;|])\s+|\n\s*\n", " ".join(text.split())):
                if mention.search(sentence) and not sentence.rstrip().endswith("?") and '?"' not in sentence:
                    self.assertTrue(refusal.search(sentence), f"{name}: {sentence[:160]}")
        self.assertNotRegex((self.DOCS / "11-data-dictionary.md").read_text(encoding="utf-8"), r"(?i)kpag|psig|suction|discharge")

    def test_what_is_not_executed_is_said_where_it_matters(self):
        for name in ("04-technical-architecture.md", "05-line-view.md",
                     "15-deployment-runner.md", "22-limitations-and-evidence.md", "23-pilot-handoff.md", "30-manual-core.md", "31-manual-semantic-model-and-report.md",
                     "32-manual-ontology.md", "33-manual-data-agent.md", "34-manual-plan.md", "35-manual-thermal-illustration.md"):
            self.assertRegex(self.read(name), r"(?i)not executed|has not been executed|nothing .{0,60} has been executed", f"{name} does not say that it has not been executed")
        self.assertIn("Not executed.", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertRegex(self.read("20-verification-checklist.md"), r"On a tenant: not executed")
        self.assertIn("**Not executed:**", (ROOT / "fabric" / "data-agent" / "question-bank.md").read_text(encoding="utf-8"))
        limits = self.read("22-limitations-and-evidence.md")
        for label in ("**Measured locally**", "**Illustrative**", "**Not tested**", "**Not executed**"):
            self.assertIn(label, limits)

    def test_the_internal_notice_and_the_handoff_are_in_their_places(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertLess(readme.index("Internal working material"), readme.index("Can a good summer plan still work in winter?"))
        for name in ("04-technical-architecture.md", "05-line-view.md",
                     "10-presenter-script.md", "12-business-brief.md", "20-verification-checklist.md", "22-limitations-and-evidence.md", "23-pilot-handoff.md",
                     "24-integration-points-not-verified.md", "30-manual-core.md", "31-manual-semantic-model-and-report.md", "32-manual-ontology.md",
                     "33-manual-data-agent.md", "34-manual-plan.md", "35-manual-thermal-illustration.md", "37-event-templates-disabled.md"):
            self.assertIn("Internal working material", self.read(name)[:400], name)
        handoff = self.read("23-pilot-handoff.md")
        for needed in ("a handoff, not a sale", "same manual and reference workflow", "Cases evaluated", "Shortlist agreement", "False-feasible cases",
                       "Modeled cost differences", "Elapsed time", "Time to a shortlist and time to an eventual signoff are separate",
                       "A file contract grants nothing", "Permission", "Licensing", "Execution", "Interface", "Data handling",
                       "Real data access, solver studies and cloud work each need their own approval",
                       "is not an authorization to publish it, to share it, to connect it to a tenant or to operate equipment"):
            self.assertIn(needed, handoff)
        for who in ("**Planning**", "**Finance**", "**A qualified engineer**"):
            self.assertIn(who, handoff)

    def test_the_line_view_is_described_as_what_it_is_and_is_not_in_the_package(self):
        guide = self.read("05-line-view.md")
        for needed in ("It is a picture of a study, not of an asset", "It is not a map and not a twin of anything", "**A class is not a status.**",
                       "one quantity at a time", "No absolute or gauge pressure is modeled at any station, and none is drawn",
                       "**Outside coverage.**", "**The plan cannot be run as written.**", "**Not executed, and not built.**",
                       "**Not tested:** any other browser, a touch screen, a screen reader", "The Fabric package has no item for the line view"):
            self.assertIn(needed, guide)
        limits = self.read("22-limitations-and-evidence.md")
        for needed in ("It is a drawing of a study, not of an asset", "A class on a segment is not a status", "There is no map under it",
                       "**Not executed, and not built:** anything for it in Fabric"):
            self.assertIn(needed, limits)
        self.assertIn("docs/05-line-view.md", (ROOT / "README.md").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "fabric" / "manifest.json").read_text(encoding="utf-8"))
        self.assertFalse([item for item in manifest["items"] if re.search(r"(?i)line[ _-]?view|\bapp\b", json.dumps(item))])
        for path in sorted((ROOT / "fabric" / "notebooks").glob("*.ipynb")):                     # no notebook draws a page
            document = json.loads(path.read_text(encoding="utf-8"))
            cells = "\n".join("".join(cell["source"]) for cell in document["cells"] if "LIBRARY = (" not in "".join(cell["source"]))
            self.assertNotRegex(cells, r"lineview|views\.build|line\.html", path.name)
        import zipfile
        names = zipfile.ZipFile(io.BytesIO(build_fabric.library_wheel())).namelist()
        self.assertIn("scenario_lab/lineview.py", names)                                         # the module travels with the library...
        self.assertFalse([name for name in names if "/assets/" in name])                        # ...and the pages do not

    def test_the_documents_describe_the_wheel_the_steps_and_the_mirror_and_claim_no_more(self):
        manual, runner, evidence = self.read("30-manual-core.md"), self.read("15-deployment-runner.md"), self.read("22-limitations-and-evidence.md")
        about = json.loads((ROOT / "fabric" / "environment" / "environment.json").read_text(encoding="utf-8"))
        self.assertIn("## 3. Environment", manual)
        self.assertIn(spec.ENVIRONMENT, manual)
        self.assertIn(f"{len([name for name in about['holds'] if name.endswith('.py')])} modules", manual)
        for needed in ("It is a mirror", "The lab's tables stay the record", "it authorizes nothing", spec.MLFLOW_EXPERIMENT, f"{spec.MLFLOW_MODEL_PREFIX}-L-01", spec.MIRROR_FILE):
            self.assertIn(needed, manual)
        for step in ("p1.environment", "p2.sql-sync", "p2.model-refresh"):
            self.assertIn(f"--confirm {step}", runner)
        self.assertIn("removes nothing", runner)
        self.assertIn("never printed and never stored", runner)
        for needed in ("Never installed by a Fabric environment", "**Not executed** against MLflow", "The runner's only call outside the Fabric API and OneLake"):
            self.assertIn(needed, evidence)
        for name in sorted(path.name for path in (ROOT / "docs").glob("*.md")):
            if name != "25-validation-log.md":                         # the log keeps what earlier versions did
                self.assertNotRegex(self.read(name), r"(?i)library inside|inside (the|this|each) notebooks?|carr(y|ies) the (lab's )?library|encoded (zip|archive)", name)
        self.assertNotRegex((ROOT / "README.md").read_text(encoding="utf-8"), r"(?i)library inside|inside (the|this|each) notebooks?")
        portable = self.read("24-integration-points-not-verified.md")
        self.assertIn("has run on a laptop only", portable)             # portable by design is a design statement, not a result
        self.assertIn("Portable by design", portable)

    def test_the_documents_say_that_a_published_agent_can_be_called_from_outside(self):
        agent, points = self.read("33-manual-data-agent.md"), self.read("24-integration-points-not-verified.md")
        for text in (agent, points):
            self.assertIn("Model Context Protocol (MCP) server", text)
            self.assertRegex(text, r"compliance\s+boundary")
        self.assertIn("It can be called, though, once it is published", agent)
        self.assertIn("do not publish it", agent)
        self.assertNotRegex(agent, r"(?s)has no path to\s+any equipment or to any system outside the workspace\. No endpoint")     # the sentence that said too little
        self.assertRegex(self.read("04-technical-architecture.md"), r"published data agent also answers as an MCP server")

    def test_the_new_answers_of_the_presenter_script_carry_the_numbers_of_the_run(self):
        script = self.read("10-presenter-script.md")                    # tests/test_lab.py holds the same numbers against the run
        for needed in ("stays 2.3 degC inside it", "The edge that binds here is the cold one, in winter", "That is how the invented line behaves",
                       "4 of 72 plans asked to be re-checked in winter, 37 of 648 over the casebook", "is a different problem, allocation, and nothing here addresses it",
                       "The regression here is the replaceable part", "can only be flagged, because its error band was not calibrated here",
                       'so "portable by design" is all that can be said', "Nothing encoded travels in a notebook", "The mirror is read by nothing"):
            self.assertIn(needed, script)

    def test_the_thermal_illustration_and_the_templates_are_described_as_what_they_are(self):
        thermal = self.read("35-manual-thermal-illustration.md")
        self.assertIn(spec.THERMAL_LABEL, thermal)
        for needed in ("Off by default", "invented, noisy offline observations", "Field validation", "Do not point it at measured data", "--enable-thermal-illustration"):
            self.assertIn(needed, thermal)
        templates = self.read("37-event-templates-disabled.md")
        for needed in ("No stream is needed for the workshop, and none exists", "Do not connect a source", "no step and no option", "templates_not_deployed"):
            self.assertIn(needed, templates)
        self.assertEqual({path.name for path in (ROOT / "fabric" / "realtime").iterdir()} - {"README.md"},
                         set(re.findall(r"`((?:event|eventhouse|eventstream)[a-z.-]*\.(?:json|kql))`", templates)))


if __name__ == "__main__":
    unittest.main()
