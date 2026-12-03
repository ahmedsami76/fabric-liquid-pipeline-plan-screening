"""Runs one of the package's notebooks on this computer, for the offline rehearsal and the tests.

    python offline_notebook.py NOTEBOOK.ipynb LAKEHOUSE_FOLDER [PARAMETERS_JSON [WHEEL]]

The notebook's own cells run unchanged. What Fabric would give them is stood in for:

  - a Spark session that keeps tables as files in the folder, and the Files area of the Lakehouse as a folder beside them;
  - the environment: the WHEEL is unpacked to a folder that is put on the import path, as a published environment puts
    its libraries into a session. Without a wheel the package is not there, and the notebook says so itself;
  - MLflow, which the training notebook's last cell asks for: a recorder that keeps what it is told in a file and loads
    the model it is given, as a tracking server would before registering it.

Nothing else is stood in for, because the notebooks ask for nothing else: none of them reaches a stream or a source.
Nothing here reaches a network.

This proves that the notebooks' code and the wheel run from start to end and that their results verify. It does NOT
prove anything about Spark, Delta, Fabric environments or MLflow in Fabric: those are stood in for.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import sys
import types
import zipfile
from pathlib import Path


class _Rows(list):
    pass


class _Frame:
    def __init__(self, folder: Path, names: list, rows: list):
        self._folder, self._names, self._rows = folder, names, rows
        self.write = self

    def mode(self, _):
        return self

    def format(self, _):
        return self

    def option(self, *_):
        return self

    def saveAsTable(self, name: str) -> None:
        (self._folder / "Tables").mkdir(parents=True, exist_ok=True)
        with (self._folder / "Tables" / f"{name}.pickle").open("wb") as handle:
            pickle.dump({"names": self._names, "rows": self._rows}, handle)

    def select(self, *names):
        places = [self._names.index(name) for name in names]
        return _Frame(self._folder, list(names), [tuple(row[place] for place in places) for row in self._rows])

    def collect(self) -> list:
        return self._rows


class _Catalog:
    def __init__(self, folder: Path):
        self._folder = folder

    def tableExists(self, name: str) -> bool:
        return (self._folder / "Tables" / f"{name}.pickle").exists()


class Spark:
    """The few calls of a Spark session that the lab's store makes."""

    def __init__(self, folder: Path):
        self._folder, self.catalog = folder, _Catalog(folder)

    def createDataFrame(self, rows, schema=None, verifySchema=True):
        names = [one.name for one in schema.fields]
        kinds = [one.kind for one in schema.fields]
        for row in rows[:50]:
            for value, kind, name in zip(row, kinds, names):
                allowed = {"StringType": str, "LongType": int, "DoubleType": float, "BooleanType": bool}[kind]
                if value is not None and (not isinstance(value, allowed) or (kind != "BooleanType" and isinstance(value, bool))):
                    raise TypeError(f"column {name} is declared {kind} and holds {value!r}")
        return _Frame(self._folder, names, list(rows))

    def table(self, name: str):
        with (self._folder / "Tables" / f"{name}.pickle").open("rb") as handle:
            stored = pickle.load(handle)
        return _Frame(self._folder, stored["names"], stored["rows"])


def _fake_modules(folder: Path) -> None:
    spark_types = types.ModuleType("pyspark.sql.types")

    def kind(name):
        return type(name, (), {"kind": name, "__init__": lambda self: None})

    for name in ("StringType", "LongType", "DoubleType", "BooleanType"):
        setattr(spark_types, name, kind(name))
    spark_types.StructField = type("StructField", (), {"__init__": lambda self, name, kind, nullable=True: (setattr(self, "name", name), setattr(self, "kind", kind.kind))[0]})
    spark_types.StructType = type("StructType", (), {"__init__": lambda self, fields: setattr(self, "fields", fields)})
    for name, module in (("pyspark", types.ModuleType("pyspark")), ("pyspark.sql", types.ModuleType("pyspark.sql")), ("pyspark.sql.types", spark_types)):
        sys.modules[name] = module


def _fake_mlflow(folder: Path) -> None:
    """A recorder in place of MLflow. It keeps what it is told in mlflow-stand-in.json and loads a model before it
    registers it, so that a model that cannot be loaded from its own artifacts is found here."""
    path = folder / "mlflow-stand-in.json"
    log = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"experiment": "", "runs": [], "registered": []}

    def save() -> None:
        path.write_text(json.dumps(log, indent=1) + "\n", encoding="utf-8")

    class _Run:
        def __init__(self, name: str):
            self.info = types.SimpleNamespace(run_id=hashlib.sha256(f"{name}/{len(log['runs'])}".encode("utf-8")).hexdigest()[:32])

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def set_experiment(name):
        log["experiment"] = name
        save()

    def start_run(run_name=None):
        log["runs"].append({"name": run_name, "params": {}, "metrics": {}, "tags": {}, "artifacts": []})
        save()
        return _Run(run_name or "")

    def log_params(values):
        log["runs"][-1]["params"].update({key: str(value) for key, value in values.items()})
        save()

    def log_metrics(values):
        log["runs"][-1]["metrics"].update({key: float(value) for key, value in values.items()})
        save()

    def set_tags(values):
        log["runs"][-1]["tags"].update({key: str(value) for key, value in values.items()})
        save()

    def log_dict(value, name):
        json.dumps(value)
        log["runs"][-1]["artifacts"].append(name)
        save()

    def log_model(artifact_path=None, python_model=None, artifacts=None, registered_model_name=None, pip_requirements=None):
        python_model.load_context(types.SimpleNamespace(artifacts=dict(artifacts or {})))
        version = 1 + sum(1 for one in log["registered"] if one["name"] == registered_model_name)
        log["registered"].append({"name": registered_model_name, "version": version, "artifact_path": artifact_path, "requirements": list(pip_requirements or [])})
        save()
        return types.SimpleNamespace(registered_model_version=str(version))

    module, pyfunc = types.ModuleType("mlflow"), types.ModuleType("mlflow.pyfunc")
    pyfunc.PythonModel, pyfunc.log_model = type("PythonModel", (), {}), log_model
    for name, value in (("set_experiment", set_experiment), ("start_run", start_run), ("log_params", log_params), ("log_metrics", log_metrics),
                        ("set_tags", set_tags), ("log_dict", log_dict), ("pyfunc", pyfunc)):
        setattr(module, name, value)
    sys.modules["mlflow"], sys.modules["mlflow.pyfunc"] = module, pyfunc


def _environment(folder: Path, wheel: Path) -> None:
    """Puts the wheel's content on the import path, as a published environment puts its libraries into a session."""
    raw = wheel.read_bytes()
    site = folder / "_environment" / hashlib.sha256(raw).hexdigest()[:16]
    if not site.is_dir():
        site.mkdir(parents=True)
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(site)
    sys.path.insert(0, str(site))


def run(notebook: Path, folder: Path, parameters: dict, wheel: Path | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    os.environ["SCENARIO_LAB_FILES_ROOT"] = str(folder / "Files" / "scenario_lab")
    _fake_modules(folder)
    _fake_mlflow(folder)
    if wheel:
        _environment(folder, wheel)
    document = json.loads(notebook.read_text(encoding="utf-8"))
    scope = {"spark": Spark(folder), "__name__": "__main__"}
    for cell in document["cells"]:
        if cell["cell_type"] != "code":
            continue
        exec(compile("".join(cell["source"]), f"{notebook.name}:{cell['id']}", "exec"), scope)      # noqa: S102  the notebook's own cells, from this repository
        if "parameters" in (cell.get("metadata") or {}).get("tags", []):
            scope.update(parameters)     # as a job does: the caller's values replace the cell's


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}, Path(sys.argv[4]) if len(sys.argv) > 4 else None)
