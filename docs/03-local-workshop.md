# The local workshop

Internal working material. The whole lab runs on one laptop with no network. This is the way to show it.

## Clean start

```bash
python -m pip install -r requirements.txt
python lab.py clean        # removes ./out if it is there
python lab.py run
```

What `run` does, in a few seconds:

| Step | Reads | Writes |
|---|---|---|
| 1. casebook | `config/lab.json` | 27 tables under `out/tables/`: the fictional line and its directed segments, the plans, 87 scenario families, 9 studies, the interval ledger of every case, and the stand-in's reference profiles for 1,836 cases |
| 2. train | the stored reference profiles | the model version, its held-out error, the error band, the coverage envelope; the fitted parameters as `out/files/models/<version>.json` |
| 3. screen | the model, the stored ledger, the studies | every candidate's cost, predicted profile, status, two headrooms, rank and evidence; the replays that the shortlists asked for; agreement with held-out data; the timing stages; the run's own checks |
| views | the tables | `out/views/planner.html`, `out/views/engineering.html`, `out/views/line.html`, and for each study a review packet under `out/exports/` |
| verify | the tables, `fabric/expected-measures.json` | one line: `Verified`, or what differs |

Run it twice and the reproducible tables are byte-for-byte the same. Change the seed in `config/lab.json` and you
get another casebook; the expected measures then no longer apply, and `run` says so instead of failing.

## The other verbs

| Command | Use |
|---|---|
| `python lab.py story` | The ten-minute story with the numbers of the last run, the two speaking lines and the timing panel |
| `python lab.py verify` | Compare the last run with the expected measures |
| `python lab.py views` | Draw the three views and the review packets again |
| `python lab.py thermal` | The optional thermal illustration: reads the file of invented observations, writes four `thermal_*` tables, adds a section to the engineering view. Not part of `run`; the next `run` removes it again |
| `python lab.py expected` | Maintainers: write `fabric/expected-measures.json` from the last run |
| `python lab.py clean` | Remove the output folder. Refuses a folder outside the repository |
| `--config FILE`, `--out FOLDER` | Another configuration; another output folder |

## The three views

Each is a single HTML file: no script, font or style from anywhere else, so they open from a USB stick. Each
links to the other two.

- **`planner.html`**: the question and its answer in one sentence; five tiles; where the change in cost comes from
  (tariff, conditions, both) and the tariff-only counterfactual; electricity against DRA in the shortlisted plans
  with the Finance line; then one study at a time with three scorecards (reference plan, lowest-cost eligible,
  higher-margin alternative), the shortlist, the replays that were asked for, what needs review, what was rejected
  and why, and the review packet to save; the evidence ladder; the timing panel; the four jobs; the cost by
  planning period; what the costs leave out.
- **`engineering.html`**: what was fitted and on what; held-out error against the baseline, one chart for each
  quantity, and where agreement is weakest; one case at a time with its prediction, error band, replay and study
  criteria, as an overlay of the signed drop and an overlay of the outlet temperature, along the line and over the
  window, with the Engineering line; how the screen's verdicts stand against reference data; the study criteria,
  the error band and the coverage envelope; the two file contracts and what is not known about them; the run's own
  checks and step timings. After `python lab.py thermal`, one more section, labelled on every row.
- **`line.html`**: the invented line as a schematic in three dimensions, with one plan under two studies, one
  drawing above the other: the pump units the plan runs at each station, the units a study takes away, and every
  directed segment marked by how its prediction stands against a study criterion, for one quantity at a time and
  one interval of the study day; beside each drawing the plan's status with its reason, its modeled cost and its
  two least headrooms; below, the whole study day as a grid of segments and intervals, the ledger of the interval
  drawn and the same numbers in tables. `docs/05-line-view.md` says how to read it and what it leaves out.

Every chart and every drawing has the same numbers in a table beside it. Every status and every class is written
as a word next to its mark. Controls are ordinary form elements and work from the keyboard, and the drawings of
the line view turn with the arrow keys. The pages follow the reader's light or dark setting. No chart puts kPa and
degrees C on one axis, and the line view marks its segments by one of the two at a time. Nothing on any page moves
by itself.

## The review packet

For each study, `out/exports/` holds three files. They are local files; nothing sends them anywhere.

| File | What it holds |
|---|---|
| `review-packet-<study>.md` | The brief held fixed, the outcome, the shortlist, the replays that were asked for, the exclusions (flagged candidates one by one, rejected candidates by reason), the evidence ladder and the open questions |
| `shortlist-<study>.csv` | The shortlisted and replayed candidates with every scorecard field and one open question each |
| `exclusions-<study>.csv` | Every candidate that is not eligible, with its status, its kind and its reason |

A packet selects nothing and approves nothing. It is what a planner would hand to an engineer who is to choose
cases for an approved solver check.

## Offline staging

For a room with no network:

1. On a connected computer, in the repository:
   ```bash
   python -m pip download -r requirements.lock -d wheelhouse --only-binary=:all: --python-version 3.11 --platform win_amd64
   ```
   Use the Python version and the platform of the presenting laptop (`manylinux2014_x86_64`, `macosx_11_0_arm64`, …).
2. Carry the repository folder, with `wheelhouse/` in it, to the presenting laptop.
3. There:
   ```bash
   python -m pip install --no-index --find-links wheelhouse -r requirements.lock
   python lab.py run
   ```
4. Or skip the live run altogether: run it beforehand and carry `out/`. The three views and the packets need
   nothing else.

The offline rehearsal of the installation (`python tools/deploy.py plan --new --offline`) needs nothing more than
the lab does.

## Future inputs: two file contracts

`config/lab.json` has two paths under `adapters`, both empty. With no path, both contracts report `unavailable`,
nothing is read, and nothing is assumed about such a file.

| Contract | Layout | For |
|---|---|---|
| `reference_export_path` | `scenario-lab-reference-export/2` | Precomputed simulation exports of study candidates |
| `model_predictions_path` | `scenario-lab-model-predictions/2` | Predictions from an existing single-line model |

- The layouts are this lab's own, described at the top of `scenario_lab/adapters.py`. They are not a claim about
  any tool's export format or any model's output, and one is never read as the other.
- A file is opened for reading and never written to. The case key (the assumptions), the line, the orientation of
  the drop, the segments, the units and the intervals are checked, and what does not match is not compared, with
  the reason. Nothing is converted, resampled, flipped or repaired.
- A supplied replay is labelled with the source class the file declares, followed by "(supplied file)".
- A supplied model's predictions are compared only where cases and quantities match, and clear nothing: they carry
  no error band calibrated here.

**A file contract grants nothing.** For each possible import five things are separate, and the table
`import_unknown` records each of them as `unknown`: permission; licensing for batch, parallel and cloud use; the
execution arrangement and the compute; the supported interface and format, with no API and no automation assumed;
and data handling. Nothing in the lab can change one of those rows.

The tests exercise both contracts with **invented** fixtures (`data/fixtures/`). No real file has been read by
anyone.
