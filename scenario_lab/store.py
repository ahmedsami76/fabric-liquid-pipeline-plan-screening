"""Where the tables live: CSV files on a laptop, Delta tables in a Lakehouse. The jobs do not know which.

Both stores take the same thing (a table name from the data contracts and one list for each column) and give the
same thing back. Both refuse a table or a column that the contracts do not list, a column of the wrong length, a
value of the wrong type and a key that is not unique, so that a mistake is found where it is made.

LocalStore is exercised by the tests. SparkStore runs only inside a Fabric notebook and has NOT been run by the
author: see docs/22-limitations-and-evidence.md.
"""
from __future__ import annotations

import csv
import math
import os
from pathlib import Path

from .contracts import Table, table


class StoreError(ValueError):
    """A table cannot be written or read as the contracts describe it."""


def _clean(entry: Table, column, values) -> list:
    """One column as plain Python values of the contract's type; None where there is no value."""
    kind = column.type
    out = []
    for value in (values.tolist() if hasattr(values, "tolist") else values):
        if value is None:
            out.append("" if kind == "string" else None)
        elif kind == "double":
            number = float(value)
            out.append(None if math.isnan(number) or math.isinf(number) else number)
        elif kind == "int":
            if isinstance(value, float) and (math.isnan(value) or value != int(value)):
                if math.isnan(value):
                    out.append(None)
                    continue
                raise StoreError(f"{entry.name}.{column.name} is a whole number; got {value!r}.")
            out.append(int(value))
        elif kind == "boolean":
            if not isinstance(value, (bool,)) and type(value).__name__ != "bool_":
                raise StoreError(f"{entry.name}.{column.name} is true or false; got {value!r}.")
            out.append(bool(value))
        else:
            out.append(str(value))
    return out


def prepare(name: str, columns: dict) -> tuple[Table, dict, int]:
    """Checks a table against its contract and returns it with clean values."""
    entry = table(name)
    if list(columns) != entry.names:
        missing = [n for n in entry.names if n not in columns]
        extra = [n for n in columns if n not in entry.names]
        raise StoreError(f"Table {name} does not match its contract. Missing: {missing or 'none'}. Not in the contract: {extra or 'none'}."
                         + ("" if missing or extra else " The columns are in a different order."))
    clean = {column.name: _clean(entry, column, columns[column.name]) for column in entry.columns}
    lengths = {len(values) for values in clean.values()}
    if len(lengths) > 1:
        raise StoreError(f"Table {name}: columns of different lengths {sorted(lengths)}.")
    count = lengths.pop() if lengths else 0
    keys = set(zip(*(clean[key] for key in entry.key)))
    if len(keys) != count:
        raise StoreError(f"Table {name}: {count - len(keys)} rows repeat the key {entry.key}.")
    return entry, clean, count


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _parse(kind: str, text: str):
    if kind == "string":
        return text
    if text == "":
        return None
    if kind == "double":
        return float(text)
    if kind == "int":
        return int(text)
    return text == "true"


class LocalStore:
    """CSV files under <root>/tables and other files under <root>/files."""
    environment = "local"

    def __init__(self, root: str | os.PathLike):
        self.root = Path(root)

    def _path(self, name: str) -> Path:
        return self.root / "tables" / f"{name}.csv"

    def write(self, name: str, columns: dict) -> int:
        entry, clean, count = prepare(name, columns)
        path = self._path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".csv.part")
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(entry.names)
            writer.writerows(zip(*([_text(value) for value in clean[n]] for n in entry.names)))
        temporary.replace(path)
        return count

    def read(self, name: str) -> dict:
        entry = table(name)
        path = self._path(name)
        if not path.exists():
            raise StoreError(f"Table {name} has not been written yet: {path} is not there. Run the job that writes it ({entry.job}).")
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.reader(handle)
            header = next(reader)
            if header != entry.names:
                raise StoreError(f"{path} does not have the columns of its contract. It was written by another version: run the lab again.")
            rows = list(reader)
        return {column.name: [_parse(column.type, row[position]) for row in rows] for position, column in enumerate(entry.columns)}

    def has(self, name: str) -> bool:
        return self._path(name).exists()

    def drop(self, name: str) -> bool:
        """Removes a table of this output folder. Says whether there was one."""
        path = self._path(table(name).name)
        if path.exists():
            path.unlink()
            return True
        return False

    def put_text(self, relative: str, text: str) -> str:
        path = self.root / "files" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return str(path)

    def get_text(self, relative: str) -> str:
        path = self.root / "files" / relative
        if not path.exists():
            raise StoreError(f"{path} is not there. Run the job that writes it first.")
        return path.read_text(encoding="utf-8")


class SparkStore:
    """Delta tables of the notebook's default Lakehouse, and files under its Files area.

    NOT TESTED by the author: it needs a Spark session. It is written against the documented PySpark API and nothing
    else; the first run in a workspace is its test, and notebook 90 checks what it wrote.
    """
    environment = "fabric"
    SPARK_TYPES = {"string": "StringType", "int": "LongType", "double": "DoubleType", "boolean": "BooleanType"}

    def __init__(self, spark, files_root: str | None = None):
        self.spark = spark
        # The Files area of the notebook's default Lakehouse, as Fabric mounts it. The variable is for rehearsals off Fabric.
        self.files_root = Path(files_root or os.environ.get("SCENARIO_LAB_FILES_ROOT") or "/lakehouse/default/Files/scenario_lab")

    def _schema(self, entry: Table):
        from pyspark.sql import types       # only present in a Spark runtime
        return types.StructType([types.StructField(column.name, getattr(types, self.SPARK_TYPES[column.type])(), True)
                                 for column in entry.columns])

    def write(self, name: str, columns: dict) -> int:
        entry, clean, count = prepare(name, columns)
        rows = list(zip(*(clean[n] for n in entry.names)))
        frame = self.spark.createDataFrame(rows, schema=self._schema(entry), verifySchema=False)
        frame.write.mode("overwrite").format("delta").option("overwriteSchema", "true").saveAsTable(name)
        return count

    def read(self, name: str) -> dict:
        entry = table(name)
        if not self.has(name):
            raise StoreError(f"Table {name} is not in the Lakehouse yet. Run the notebook that writes it ({entry.job}).")
        rows = self.spark.table(name).select(*entry.names).collect()
        return {column.name: [("" if row[position] is None else row[position]) if column.type == "string" else row[position] for row in rows]
                for position, column in enumerate(entry.columns)}

    def has(self, name: str) -> bool:
        return bool(self.spark.catalog.tableExists(name))

    def put_text(self, relative: str, text: str) -> str:
        path = self.files_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return str(path)

    def get_text(self, relative: str) -> str:
        path = self.files_root / relative
        if not path.exists():
            raise StoreError(f"{path} is not in the Lakehouse. Run the notebook that writes it first.")
        return path.read_text(encoding="utf-8")
