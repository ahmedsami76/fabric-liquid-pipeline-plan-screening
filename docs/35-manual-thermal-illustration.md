# Manual deployment 6: the optional thermal illustration

Internal working material. **Off by default**, outside the ten-minute story, and for an authorized installation
only when it is put into Fabric at all. On a laptop it is one command and needs nothing.

## What it is, and what it is not

Thermal calibration is one of the four jobs of a hydraulics team: simulate, compare modeled temperatures with
observed ones, revise a thermal parameter, check again. It is a different job from the one this lab does, which
compares a screening model with a simulator.

This illustration shows only the **shape** of that job:

1. It reads a file of **invented, noisy offline observations** of segment outlet temperature from disk:
   `data/fixtures/invented_offline_observations.csv`, 768 rows for 8 invented families.
2. It models the same temperatures with the stand-in, for the invented conditions written in the same file.
3. On the four families marked `calibration` it finds the one value of a heat-exchange factor that brings the
   modeled temperatures closest to the invented observations.
4. It replays that value on the four families marked `replay`, and reports the difference before and after.

| It is | It is not |
|---|---|
| A demonstration of mechanics, on numbers this repository made up | **Field validation**, of this lab or of anything |
| Read from a file, once, by a notebook or a command | A stream, a monitor, a drift detector or a calibration service |
| Isolated: four tables that nothing else reads | An input to the surrogate, the screen, the ranking, the costs or the evidence ladder |

Every row it reads and writes carries the label **"invented offline observation — not field data"**. A file with
a row that lacks the label is refused.

**Do not point it at measured data.** The parameter `observations_file` exists so that another *invented* file in
the same layout can be tried. Reading real observations is a different piece of work with its own approval, its
own data handling and its own review; relabelling real data as invented in order to get it past the check is
exactly what this guide forbids.

## On a laptop

```bash
python lab.py run
python lab.py thermal
```

`run` leaves no thermal table behind. `thermal` writes four tables and adds a section to the engineering view.
Expect, measured locally:

| | Before | After |
|---|---|---|
| Heat-exchange factor | 1.00 (the stand-in's own) | **1.34** fitted. The file was invented with 1.3, a ground-temperature offset of −0.4 °C and noise |
| RMSE on the calibration-only families | 1.80 °C | 0.35 °C |
| RMSE on the replay families | 1.80 °C | 0.34 °C |

What is left after the adjustment is about the size of the noise that was added when the file was invented
(standard deviation 0.35 °C). The fit comes close to a number that the author chose. That checks the arithmetic
and proves nothing about a pipeline. A difference here is modeled minus observed.

## In Fabric, way A: let the runner do it

**Not executed.** Phase 1 must be there.

```bash
python tools/deploy.py plan --enable-thermal-illustration
python tools/deploy.py apply --approve DIGEST --enable-thermal-illustration
```

It imports notebook `10_thermal_illustration`, creates the pipeline `pl_thermal_illustration`, runs it, then runs
the notebook once more with a label of its own and reads the result file. `p4.gate` passes only when the measures
match the expected ones **and every row carries the label**. It creates no Eventhouse, no eventstream and no
connection, and it installs no package of its own: like the other notebooks it imports the lab's library from the
environment `ScenarioLabEnv`.

## In Fabric, way B: by hand

**Not executed.** Do `docs/30-manual-core.md` first.

1. In the workspace: Import, Notebook, From this computer: `fabric/notebooks/10_thermal_illustration.ipynb`.
2. Open it. Add `ScenarioLabLH` as its **default** Lakehouse, and choose the environment `ScenarioLabEnv` on its
   ribbon, as for the other notebooks.
3. Leave the parameter cell as it is: `observations_file = ""` means the invented file that travels with the
   library, in the wheel.
4. Run all.

The notebook stages the invented file at `Files/scenario_lab/thermal/invented_offline_observations.csv`, so that
it can be opened and read by a person, reads it from there, and writes:

| Table | Rows | Holds |
|---|---|---|
| `thermal_family` | 8 | The invented conditions of each family and its role |
| `thermal_observation` | 768 | Each invented observation beside the modeled temperature before and after |
| `thermal_adjustment` | 1 | The factor searched for (0.6 to 1.8 in 61 steps), the value found, RMSE before and after |
| `thermal_comparison` | 8 | Bias and RMSE of each family, before and after |

It prints `"passed": true`, `"every_row_labelled": true` and the label, and writes
`Files/scenario_lab/deployment/gate-thermal-manual.json`.

If you want it as a pipeline: New item, Pipeline, name `pl_thermal_illustration`, one Notebook activity named
`10 Thermal illustration`. `fabric/pipelines/pl_thermal_illustration.json` is the same thing as a definition.

## Check that it is alone

- The Lakehouse has 51 tables instead of 47. The other 47 are unchanged: run `90_verify_install` again and it
  still prints `"difference_count": 0`.
- None of the four tables is in the semantic model, the report, the ontology or the data agent's selection. Do
  not add them: a chart that puts "observed" beside the lab's predictions would say something the lab cannot say.
- `python tools/deploy.py reset-preview` lists the notebook and the pipeline as items of the package, and nothing
  that looks like a stream.

## Removing it

Delete the pipeline, the notebook and the four `thermal_*` tables. `docs/21-reset-and-teardown.md` has the
order. Nothing else depends on them.

## If the room asks for something that plays

Show the engineering view's thermal section after `python lab.py thermal`, or run notebook 10. Both read an
invented file from disk. No stream is needed for the workshop, and none exists:
`docs/37-event-templates-disabled.md`.
