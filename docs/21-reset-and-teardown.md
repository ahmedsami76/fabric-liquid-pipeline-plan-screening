# Reset and teardown

Internal working material. The runner deletes nothing. Removing is always yours, and always one of the things
below. A reset is scoped: it touches the output folder of a local run, or one deployment's own workspace, and
nothing else. The originals (the configuration, the fixtures, the package) are never changed by a run.

## See what a teardown would remove

```bash
python tools/deploy.py reset-preview            # add --offline for a rehearsal
```

It lists every item in the deployment's workspace and says where each comes from:

- *from the package's manifest*: the runner created it;
- *made by Fabric beside one of the package's items*: the SQL analytics endpoint of the Lakehouse, the graph of the
  ontology, the SQL database of the Plan item, and the experiment and the registered model that the training
  notebook's MLflow mirror writes;
- *NOT from this package*: somebody else put it there. Move it first if it matters.

It removes nothing.

## Local reset

```bash
python lab.py clean        # removes ./out, and only a folder inside the repository
```

A rehearsal lives entirely in `.deploy/<suffix>/`. Delete that folder to forget it.

The thermal illustration is removed from a local output folder by the next `python lab.py run`: with the
illustration off, a run's output carries none of an earlier one.

## Run the lab again in the same workspace

Nothing has to be removed for that. Every job overwrites its own tables. To run the batch again:

```bash
python tools/deploy.py plan
python tools/deploy.py apply --approve DIGEST --resubmit p1.run
```

or open the pipeline `pl_scenario_lab_batch` in the workspace and select Run, then run notebook `90_verify_install`.

## Remove a deployment from Fabric

Everything the package creates is inside one workspace, so a teardown is one action:

1. `python tools/deploy.py reset-preview` and read the list.
2. In the Fabric portal: the workspace `PipelineScenarioLab-<suffix>`, Workspace settings, Remove this workspace.
   Or run the `az rest --method delete …` line that `reset-preview` prints.
3. Delete `.deploy/<suffix>/` on your computer.

Removing the workspace removes the Lakehouse and its tables, the notebooks, the pipelines, the semantic model, the
report, and, where you opted in, the ontology and its graph, the data agent, the Plan item and its SQL database,
and the thermal notebook, its pipeline and its tables. Fabric keeps a removed workspace for a retention period
during which an administrator can restore it.

Nothing outside the workspace was created: no capacity, no tenant setting, no connection in another workspace, no
Azure resource. If you turned tenant settings on for the previews, turning them off again is your decision; other
people may rely on them.

## Remove one part only

In the portal, delete the item. Dependents first:

| To remove | Delete, in this order |
|---|---|
| The thermal illustration | pipeline `pl_thermal_illustration`, notebook `10_thermal_illustration`, the four tables `thermal_*` in the Lakehouse, and the folders `Files/scenario_lab/thermal` and the `gate-thermal-*` files under `Files/scenario_lab/deployment` |
| The Plan item | `ScenarioLabPlan`, then the SQL database Fabric made beside it |
| The data agent | `ScenarioLabAgent` |
| The ontology | the data agent first if it uses it, then `ScenarioLabOntology`; its graph goes with it |
| The report and the model | the report, then the semantic model |

Afterwards `python tools/deploy.py plan` shows those steps as `will run` again (or as `DRIFT`), and does nothing
about them until you approve a plan.
