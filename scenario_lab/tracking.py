"""An optional mirror of one training to an MLflow tracking server: a run with its parameters and held-out error, and a
registered model for the line.

It is a mirror and nothing more. The lab's own tables stay the record: the verification reads them and never reads a
tracking server, and no status, rank or evidence depends on what is written here. If the mirror cannot be written,
the batch is not affected: mirror() returns the reason and raises nothing.

The mlflow module is handed in by the caller. This package never imports it, so the local lab needs numpy and nothing
else, and the tests hand in a stand-in. In a Fabric notebook the session's own mlflow writes to the workspace:
set_experiment makes an Experiment item when the name is new, and registering makes an ML model item.

What is registered is the screening surrogate of one line. It is a ridge regression fitted on a synthetic casebook
against a stand-in generator. Registering it says where its parameters are and what its held-out error was; it does not
make it a validated model, and it authorizes nothing.
"""
from __future__ import annotations

import json
import os
import re

from . import __version__

EXPERIMENT = "ScenarioLabTraining"
MODEL_PREFIX = "ScenarioLabSurrogate"
RECORDED, PARTLY, NOT_RECORDED, OFF = "recorded", "run recorded, model not registered", "not recorded", "switched off"
PARAMETERS = "parameters"


def model_name(line_id: str) -> str:
    """One registered model for each line: the line is in the name."""
    return f"{MODEL_PREFIX}-{re.sub(r'[^A-Za-z0-9_-]', '-', str(line_id))}"


def _key(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-. /]", "_", name)


def _status(line_id: str, experiment: str) -> dict:
    return {"state": NOT_RECORDED, "experiment": experiment, "registered_model": model_name(line_id), "run_id": "", "model_version": "",
            "run_recorded": False, "model_registered": False, "notes": [],
            "what_it_is": "A mirror of the training for people who look for models in MLflow. The lab's tables are the record; nothing reads this back."}


def switched_off(line_id: str, experiment: str = EXPERIMENT) -> dict:
    return {**_status(line_id, experiment), "state": OFF, "notes": ["The parameter mlflow_mirror was not 'on'. Nothing was sent."]}


def unavailable(line_id: str, why: str, experiment: str = EXPERIMENT) -> dict:
    return {**_status(line_id, experiment), "notes": [why]}


def python_model(mlflow):
    """The surrogate as an MLflow Python model: it loads the stored parameters and predicts the output channels from a
    feature matrix. Loading it needs this package, as the fitted parameters are only numbers."""

    class Surrogate(mlflow.pyfunc.PythonModel):
        def load_context(self, context):
            from scenario_lab import models
            with open(context.artifacts[PARAMETERS], encoding="utf-8") as handle:
                self.ridge = models.Ridge.from_dict(json.load(handle)["surrogate"])

        def predict(self, context, model_input, params=None):
            import numpy as np
            return self.ridge.predict(np.asarray(model_input, dtype=float))

    return Surrogate()


def mirror(mlflow, record: dict, line_id: str, folder: str, experiment: str = EXPERIMENT) -> dict:
    """Sends one training record (job_train.Training.tracking_record) and says what happened. Never raises."""
    status = _status(line_id, experiment)
    try:
        mlflow.set_experiment(experiment)
        with mlflow.start_run(run_name=record["run_name"]) as run:
            status["run_id"] = str(run.info.run_id)
            mlflow.log_params(record["params"])
            mlflow.log_metrics({_key(name): float(value) for name, value in record["metrics"].items()})
            mlflow.set_tags(record["tags"])
            mlflow.log_dict(record["artifact"], f"{PARAMETERS}/{record['artifact_name']}")
            status["run_recorded"] = True
            try:
                local = os.path.join(folder, record["artifact_name"])
                with open(local, "w", encoding="utf-8") as handle:
                    json.dump(record["artifact"], handle, sort_keys=True)
                wanted = {"python_model": python_model(mlflow), "artifacts": {PARAMETERS: local}, "registered_model_name": status["registered_model"],
                          "pip_requirements": ["numpy", f"scenario-lab=={__version__}"]}
                try:
                    logged = mlflow.pyfunc.log_model(artifact_path="model", **wanted)
                except TypeError:                       # a newer MLflow names the first argument differently
                    logged = mlflow.pyfunc.log_model(name="model", **wanted)
                status["model_registered"] = True
                status["model_version"] = str(getattr(logged, "registered_model_version", "") or "")
            except Exception as error:      # noqa: BLE001  the mirror must never stop a batch
                status["notes"].append(f"The model was not registered: {type(error).__name__}: {str(error)[:300]}")
    except Exception as error:              # noqa: BLE001  the mirror must never stop a batch
        status["notes"].append(f"The run was not recorded: {type(error).__name__}: {str(error)[:300]}")
    status["state"] = RECORDED if status["model_registered"] else PARTLY if status["run_recorded"] else NOT_RECORDED
    return status
