# Invented fixtures

Internal working material. The three CSV files in this folder are **invented**. No measurement was collected to
make any of them, and none of them is, or resembles, an export of any real tool, the output of any real model, or
a record of any real pipeline. They are written from the seed by `python tools/make_fixtures.py`.

## Two files for the two read-only file contracts

`reference_export.csv` and `model_predictions.csv` exist only so that the tests can exercise the two file
contracts in `scenario_lab/adapters.py`.

- Their values come from this lab's own seeded stand-in generator with a made-up offset added.
- They declare the sources `invented_reference_fixture` and `invented_model_fixture`.
- They follow the lab's own layouts, `scenario-lab-reference-export/2` and `scenario-lab-model-predictions/2`: one
  row for each study, plan, interval and directed segment, with a signed drop (`dp_kpa`, and `dp_orientation`
  saying `upstream_minus_downstream`) and an outlet temperature. Those layouts are not a claim about the export
  format of any tool or the output format of any model.
- Some of their content is wrong on purpose, so that the tests can check what a contract refuses and what the
  evidence table reports as mismatched: a drop in `psi`, a drop the other way round, a case key of other
  assumptions, a study that does not exist, a 30-minute interval. Nothing is converted, flipped or repaired.

Nothing in the default run reads them: both paths in `config/lab.json` are empty, and both contracts report
`unavailable`. A file contract grants no permission, licence, execution arrangement, interface or data handling.

## One file for the optional thermal illustration

`invented_offline_observations.csv` holds 768 **invented, noisy offline observations** of segment outlet
temperature for 8 invented families: 4 marked `calibration`, 4 marked `replay`.

- It is made by running the stand-in with another heat-exchange factor and ground temperature than the lab's, and
  adding noise. `scenario_lab/thermal.py` is the only place that knows how.
- Every row carries the label "invented offline observation — not field data". A file with a row that lacks the
  label is refused.
- It is read only by `python lab.py thermal` and by notebook `10_thermal_illustration`, both optional and off by
  default. No model, status, rank, cost or evidence of the lab uses it or what is fitted to it.
- It is not field data and the illustration is not field validation.
