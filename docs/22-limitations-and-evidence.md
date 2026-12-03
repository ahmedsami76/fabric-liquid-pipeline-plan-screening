# Limitations and evidence

Internal working material. What every number and every part of this repository rests on. Four labels are used
throughout:

- **Measured locally**: produced by running this code on the author's machine on 2 December 2026.
- **Illustrative**: invented to make the lab work. Not a property of any real pipeline, tariff or product.
- **Not tested**: written with care and never run, or run only against a stand-in.
- **Not executed**: the label of every cloud installation and every cloud verification in this repository. The
  package was authored and checked offline; nobody has installed it or verified it in a tenant.

## Where it has been run

On Linux, and nowhere else. The lab and the runner are plain Python, so macOS and WSL should behave the same.
**Native Windows: not tested.** What differs there was written with care and never run: the runner looks
up the Azure CLI by its full path, asks Windows whether another apply is still running instead of signalling the
process, and every file is read and written as UTF-8 with LF line ends (`.gitattributes` keeps a checkout that
way). On Windows, run the lab and the runner under WSL.

## The stand-in is not a solver

`scenario_lab/physics.py` generates, from a few textbook-shaped relations and a seed, the two quantities this lab
deals in: the signed pressure drop on each directed segment (upstream minus downstream, kPa of differential) and
the temperature at each segment's outlet. It exists so that the lab has reference data with plausible trade-offs.
It is **not a hydraulic solver**, and nothing it produces is a hydraulic result.

It leaves out, among much else: transients and surge; batches and interfaces between liquids; slack flow; an
elevation profile (each segment has one static term); real pump curves, controls and minimum-flow limits;
pressure-dependent density; heat transfer worth the name; thermal lag from one interval to the next (every
interval is an independent steady state); station piping losses; anything about a real DRA product beyond one
saturating curve. One liquid, one line.

It also produces **no absolute and no gauge pressure**, at a station or anywhere else, and the lab reconstructs
none. A drop on a segment is a difference between two points; it cannot say what the pressure at either point is.
A study allowance on a drop is therefore an illustrative number for a difference, not a limit on a station.

Every result that comes from the stand-in is labelled `synthetic_stand_in`. The "reference-checked" rung of the
evidence ladder means *compared with this generator*, unless an authorized file is supplied through a file
contract.

## The four jobs, and what is not here

| Job | Here |
|---|---|
| Recurring thermal calibration against observations | An optional illustration on invented observations. See below. Never field validation |
| Steady-state idea comparison | The lab |
| Specialist detailed transient studies | Nothing. Independent steady-state intervals say nothing about a transient |
| Routine batch or operating-plan comparison | Abstract plan alternatives only. No batch is tracked or scheduled, no equipment is dispatched |

## The model

| Fact | Value (measured locally) | Read it as |
|---|---|---|
| Training scenarios | 40 families, 954 cases | Small. Enough for a ridge regression on synthetic data |
| Tuning and calibration | 9 families (216 cases) to choose the penalty; 10 families (234 cases) for the error bands, **4 of them winter** | The winter band rests on 90 cases from four families |
| Held-out test | 13 families, 270 cases, 25,920 profile rows | Small, and rows of one family are not independent. Every rate below has a wide uncertainty that the lab does not compute |
| Mean absolute error, test | segment drop 42.6 kPa; outlet temperature 0.132 °C | Against 248.2 kPa and 1.503 °C for the baseline of group means |
| Other error measures, test | RMSE 58.5 kPa and 0.171 °C; 95th percentile 125.8 kPa and 0.359 °C; largest 272.8 kPa and 0.609 °C; bias −3.8 kPa and −0.028 °C; R² 0.9928 and 0.9992 | Bias is prediction minus reference. R² is high because the generator is smooth; it says little here |
| The same model on a season and load never trained on (8 families, 162 cases) | segment drop 91.0 kPa; outlet temperature 0.185 °C | Twice as wrong on drop outside its coverage, which is why the screen makes no candidate eligible there |
| Error band coverage, test overall | 94.3 % (drop) and 88.2 % (temperature) of values inside a band calibrated for 90 % | |
| Error band coverage, **test, winter** | **79.4 % (drop), 71.8 % (temperature)** | **The band is too narrow in winter.** A winter "eligible" is weaker than a summer one. See the first finding below |
| Error band coverage, never-trained season and load | 71.2 % (drop), 65.6 % (temperature) | The band means little outside coverage |
| Made eligible by the screen on held-out data | 98 of 270 cases; 56 flagged; 116 rejected | |
| …of which outside a criterion in reference data | **0 of 98** | No false-feasible case **in this sample**. With none in 98, a true rate of about 3 % is still compatible with what was seen, and more than that because cases of one family move together |
| Rejected by the screen, inside every criterion in reference data | 0 | No false rejection in this sample |
| What a point prediction alone would have made eligible | 140 cases, **6 of them outside a criterion** in reference data | What the error band is for. Its cost is yield: 134 cases are inside the criteria in reference data and 98 were made eligible |

The surrogate is a ridge regression on features that encode a guess at the physics (a flow power for friction, a
saturating term for DRA, an exponential for heat exchange, the work of each running pump unit), with constants of
its own that are deliberately not the generator's. It still learns a generator that was built from similar shapes.
**It is trained and evaluated against its own simulation data, not against measured field data**, so its accuracy
here says little about how any model would do against an approved solver or a real line.

### Two findings to say out loud

1. **The winter error band under-covers.** It is one half-width for each season, segment and quantity: the 90th
   percentile of the absolute error on the calibration families. Winter has four of those. On winter test families
   79 % of drops and 72 % of temperatures fall inside a band meant for 90 %. The band is not widened to hide this:
   the number is on the engineering view and in `model_metric`. A pilot would calibrate on more winter families, or
   condition the band on load.
2. **In the winter study the replays agree with the criteria and not with the band.** For the two shortlisted
   plans, 52 % and 33 % of the replayed values are inside the error band. Both replays are still inside every
   criterion (drop headroom 66 kPa and 244 kPa in the replay, against 192 kPa and 394 kPa predicted). The shortlist
   stands; the margin an engineer would read from the prediction is too generous, and the view says so in the
   answer to "Where is agreement weakest?".

## The screen and the costs

- **Study criteria are illustrative.** The temperature study band and the segment-drop study allowances are
  numbers in `config/lab.json`. They are not operating limits of anything, and no status authorizes an operation.
- **Eligible means "worth an approved solver study"**, for a candidate whose prediction with its error band is
  inside both criteria and inside the training coverage. A flag is never cleared by a point prediction, and a
  replay never upgrades a status.
- **Tariffs, the DRA price, the currency, plan classes, rated flows, seasons and liquid properties are
  illustrative.**
- **Costs are modeled, for one study day**, and cover electricity and DRA only. Left out: demand and fixed
  charges, pump starts and maintenance, labour, DRA logistics and storage, losses and shrinkage, carbon costs, and
  every capital cost. A difference between two modeled costs is not a saving, and nothing here is a return.
- **The cost plan by period** carries one study day into thirty. It is arithmetic, not a forecast.
- **Timings are measured locally** on one machine for this synthetic casebook, and are computation only. No
  person's work was observed, so every stage with a person in it says "not measured". Time to a shortlist says
  nothing about time to an engineering signoff, and the lab does not add an imagined human time to a measured one.

## The line view

`out/views/line.html` draws the invented line as a schematic in three dimensions, with one plan under two studies.
`docs/05-line-view.md` says how to read it.

- **It is a drawing of a study, not of an asset.** Every mark is read from the tables of a finished run. Nothing
  in it is connected to a source, a stream or a machine, nothing in it moves by itself, and it is not a twin of
  anything.
- **The shapes are illustrative.** Stations, pump units, pipes and the delivery point are drawing conventions:
  not to scale, and standing for no equipment. Stations are placed by their order. No distance, height, bearing or
  route exists in the lab, and none is drawn. There is no map under it, and there must not be one: an invented
  line on a real map would look like a place.
- **A class on a segment is not a status.** It says how one prediction stands against one illustrative study
  criterion, by the screen's own comparisons. **Measured locally:** for all 648 candidates and both quantities, the
  classes drawn agree with the standing the screen stored. A segment marked inside is not a clearance of anything.
- **Two kinds of prediction carry no class** and are drawn grey with the reason beside them: one from inputs
  outside coverage, and one of a plan that asks for a pump unit the study takes away.
- **The interval control reads independent steady-state slices.** It is not a simulation through time. For a plan
  that delivers evenly, the 24 intervals have the same drops and temperatures by construction.
- **Which unit of a station is unavailable is not a study input.** The drawing marks the last ones, and says so.
- **Not tested:** any browser other than a headless Chromium, a touch screen, a screen reader, a high-contrast
  setting, printing. The page was looked at by the author in screenshots, in light and in dark and at three widths.
- **Not executed, and not built:** anything for it in Fabric. The package has no item for the line view.

## The optional thermal illustration

Off by default. `python lab.py thermal` reads `data/fixtures/invented_offline_observations.csv`, a file of
**invented, noisy observations** that this repository generated from the same relations with another
heat-exchange factor, a ground-temperature offset and added noise. It fits one factor on four calibration-only
families and replays four others.

| Fact | Value (measured locally) | Read it as |
|---|---|---|
| Factor fitted | 1.34, against 1.3 used to invent the file | The fit comes close to a number that the author chose. That is a check of the arithmetic |
| RMSE on the calibration-only families | 1.80 °C before, 0.35 °C after | |
| RMSE on the replay families | 1.80 °C before, 0.34 °C after | What is left is about the size of the noise that was added (standard deviation 0.35 °C) |

It shows the mechanics of one of the team's four jobs. **It is not field validation**, of this lab or of
anything. Every row carries the label "invented offline observation — not field data". No model, status, rank,
cost or evidence of the lab reads these tables, and they are in no semantic model, report, ontology or agent.

## The Fabric package: what each part rests on

**Nothing below has been executed on a tenant.** No workspace was created, nothing was imported, no preview was
called. "Proven elsewhere" means the same call was made on a real tenant by the deployment runner of the sister
demo in November 2026; it does not mean this package was.

| Part | Written against | Checked offline | State |
|---|---|---|---|
| Workspace, Lakehouse, notebook import, running a notebook, reading a notebook's result file through OneLake | Calls proven elsewhere | Rehearsed against the stand-in workspace | **Not executed** |
| `SparkStore` (writing and reading Delta tables) | The documented PySpark API | Its logic runs against a stand-in session that checks column types | **Not executed** with Spark |
| The library as a wheel | Written by `tools/build_fabric.py` without a build tool: a wheel is a zip archive with four small description files | Built twice to the same bytes. Every file inside equals the repository's. Unpacked and imported in a fresh interpreter it gives the same digest and finds its own three files. Runs on Python 3.11 with numpy 1.26, the pairing of Fabric Runtime 1.3, with the same measures | Measured locally, off Fabric. **Never installed by a Fabric environment** |
| Environment `ScenarioLabEnv`: create, send the wheel, publish | Microsoft's reference for Create Environment, Upload Custom Library (the file itself, `application/octet-stream`) and Publish Environment (`beta=false`, long-running), read on 2 December 2026 | Rehearsed against the stand-in, including a publish that fails and a foreign build of the library | **Not executed.** If a call differs, the portal does the same in minutes (`docs/30`) |
| A notebook attached to an environment | Microsoft's article on notebooks and the public API: `dependencies.environment` in the notebook's metadata | Rehearsed; the stand-in refuses a notebook that is not attached | **Not executed** |
| The notebooks' steps | — | The notebooks' own cells run on a laptop from the unpacked wheel, with verification passing; a job run a step at a time writes what the whole run writes | Measured locally, off Fabric |
| Sync of the SQL analytics endpoint | Microsoft's reference for Refresh Sql Endpoint Metadata, read on 2 December 2026 | Rehearsed, with a table that fails and a table that is missing | **Not executed** |
| One refresh of the semantic model | Microsoft's Power BI reference for Refresh Dataset In Group and Get Refresh History In Group | Rehearsed, with a refresh that fails | **Not executed.** The runner's only call outside the Fabric API and OneLake |
| The MLflow mirror of the training | The MLflow calls in Microsoft's Fabric data science articles: `set_experiment`, `start_run`, `log_params`, `log_metrics`, `set_tags`, `log_dict`, and `pyfunc.log_model` with a registered model name | Exercised against a recorder that loads the model from its own file before it registers it; the loaded model predicts as the fitted one | **Not executed** against MLflow: the lab has never imported it. If it fails in Fabric the batch is not affected, and `tracking/mlflow-mirror.json` in the Lakehouse Files says why |
| Pipelines (`TridentNotebook` activities) | Microsoft's reference for the pipeline definition | Structure only | **Not executed** |
| Running a pipeline as a job | Microsoft's Job Scheduler reference (`jobType=Pipeline`) | Rehearsed | **Not executed** |
| Semantic model (TMDL, Direct Lake over the SQL endpoint) | The shape of Microsoft's published sample for creating one over REST | Names and references are consistent with the contracts; one filter path between any two tables; no relationship between a profile table and a cost table | **Not executed.** No TMDL validator was available |
| Report (PBIR), six pages | Microsoft's report-definition article; `byConnection` with `semanticmodelid=` | **Every file validates against Microsoft's published PBIR JSON schemas** | **Not executed.** Never opened in Power BI Desktop, never imported. A schema-valid report can still fail to import or render |
| The engineering drill-through | The page schema's `pageBinding` of type `Drillthrough` with two drill-through filters | Schema-valid | **Not executed.** The likeliest single thing in the report to need a hand. `docs/31` says how to rebuild it in two minutes |
| Ontology (TMDL, current experience), 22 entity types | The shape of Microsoft's published sample, including table annotations (`ONT_…`) that the sample uses and the reference does not describe | Entities, keys, properties and relationships are consistent with the contracts | **Not executed.** Preview. Rules, metrics and time series are not authored: there was no proven syntax to write them from |
| Data agent, read-only | The same sample: staging settings, data sources, the ontology attached through the agent's definition, publish | Rehearsed | **Not executed.** Preview. No agent has answered a question |
| Plan item | Microsoft's Create Plan reference, without a definition | Rehearsed | **Not executed.** Preview. The planning sheet is built by hand: the definition format had no complete published example |
| Thermal illustration: notebook 10 and its pipeline | The same notebook and pipeline patterns as phase 1 | Rehearsed; the notebook's code runs and its gate checks the label on every row | **Not executed** |
| Event templates under `fabric/realtime/` | — | Checked to be inert: every command commented out, nothing enabled, no source | **Not deployable** by the runner, and not meant to be |

## What a rehearsal does and does not prove

`--offline` runs every step against a stand-in workspace that is strict about what it is given, and runs the
notebooks' own cells. It proves that the runner's logic holds, that the package is consistent, and that the
notebooks' code produces tables that verify. **It proves nothing about Fabric**: whether the service accepts a
definition, how long Spark takes to start, how a preview behaves, what a region lacks. A first apply on a tenant
would be the test. It is a separate decision, and `docs/23-pilot-handoff.md` says what to watch for if it is taken.

## What was never built, on purpose

No stream, no connected source, and nothing that runs on import. No write-back to equipment. No recommendation
that turns into a control action. No automated approval. No maintenance prediction: a planned unavailability is a
study input. No capital-investment comparison. No claim of savings, of a return, or of a faster signoff. No
reconstruction of absolute or gauge pressure. Nothing with a real name, coordinate, limit, tariff or price in it.
No map under the line view, no route, no road or rail transport, and no motion on any page.
