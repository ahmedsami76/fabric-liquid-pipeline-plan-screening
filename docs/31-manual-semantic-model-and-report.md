# Manual deployment 2: the semantic model and the report

Internal working material, for an **authorized installation only**. Phase 2 of the runner, by hand. **Not
executed: nobody has followed these steps.** Three ways, most automatic first. Do `docs/30-manual-core.md` first:
the tables must exist.

What you are building: an **executive comparison** (Decision, Scorecards, Cost) and an **engineering
drill-through** (Engineering evidence), with two pages of supporting facts (Model and data; Timing, checks and
future inputs).

## The shape of the model, and why

One rule decides the relationships: **a profile row must never repeat a ledger total.** A candidate has one cost
and 96 profile rows (24 intervals on 4 directed segments). If the two were joined, a cost would be counted 96
times as soon as a segment appeared in a visual.

| Kind | Tables | Related to |
|---|---|---|
| One row for each candidate of a study | `study_ranking`, and key to key with it `case_cost`, `case_screening`, `case_evidence` (on `study_case_id`) | `study_ranking` to `study` and to `plan_candidate` |
| One row for each interval of a candidate | `case_interval_cost` | `study`, `plan_candidate`, `ref_interval` |
| One row for each interval and segment of a candidate | `case_profile_prediction`, `replay_profile` | `study`, `plan_candidate`, `ref_segment`, `ref_interval` only |

There is **no relationship between a profile table and a cost table**, in either direction. Every filter flows
from a dimension to a fact, one way. The profile measures return a value only when one study, one plan and one
segment are chosen, so a line chart shows one candidate's drop on one segment and never an average across them.

## Two things first, whichever way you take

The runner does both since version 2.2.0 (`p2.sql-sync`, `p2.model-refresh`). By hand:

1. **The SQL analytics endpoint must list the tables.** It syncs by itself, some time after the notebooks wrote
   them. Open the SQL analytics endpoint of `ScenarioLabLH` and look for `study_summary`. If the tables are not
   there, choose Refresh on the endpoint's page and wait. A semantic model made before then can fail or show nothing.
2. **Refresh the semantic model once after it is made.** In the workspace: the semantic model `Scenario Lab`,
   Refresh now. For a Direct Lake model this reads no data into the model: it points the model at the tables as
   they are. A model that was never refreshed can show empty visuals, and so can one that was refreshed before
   the batch was run again.

## Way A: the Power BI project, in Power BI Desktop

`fabric/powerbi/ScenarioLab.pbip` is a Power BI project: the semantic model as TMDL, the report as PBIR.

1. Find the SQL analytics endpoint of `ScenarioLabLH`: in the workspace, the Lakehouse's SQL analytics endpoint,
   Settings, SQL connection string. Copy it. Copy the endpoint's ID from its address in the browser as well.
2. In a **copy** of `fabric/powerbi/`, open `ScenarioLab.SemanticModel/definition/expressions.tmdl` in a text
   editor. Replace `{{SQL_ENDPOINT}}` with the connection string and `{{SQL_DATABASE}}` with the endpoint's ID.
   (Work on a copy: `python tools/package_check.py` refuses a changed file under `fabric/`.)
3. Open `ScenarioLab.pbip` in Power BI Desktop (a version that reads TMDL and PBIR projects). Sign in.
4. Publish to your workspace.

The report files validate against Microsoft's published PBIR schemas. They have **never been opened in Power BI
Desktop**. Two things to know if Desktop objects:

- **A visual.** Delete that visual's folder under `ScenarioLab.Report/definition/pages/<page>/visuals/` and build it
  again by hand from the table in way C.
- **The drill-through.** It is the part of the report with the least to stand on: a `pageBinding` of type
  `Drillthrough` and two filters with `howCreated: "Drillthrough"` in
  `ScenarioLab.Report/definition/pages/evidence/page.json`. If the page does not load, delete the `pageBinding`
  object and the `filterConfig` object from that file. The page then opens as an ordinary page with its three
  slicers, and you can add the drill-through in Desktop in two minutes: open the page, and drag `study[study_id]`
  and `plan_candidate[plan_id]` into "Add drill-through fields here" in the Visualizations pane.

## Way B: the REST calls the runner makes

For someone who prefers `az rest` to the runner. In all of them, `--resource https://api.fabric.microsoft.com`.

1. Semantic model: `POST https://api.fabric.microsoft.com/v1/workspaces/{workspaceId}/semanticModels` with
   `displayName`, and `definition` with `format: "TMDL"` and one part for `definition.pbism` and for each file under
   `definition/`, each as `{"path", "payload" (base64), "payloadType": "InlineBase64"}`, after replacing the two
   markers as in way A.
2. Report: `POST …/workspaces/{workspaceId}/reports` with `displayName` and `definition.parts`: `definition.pbir`
   made from `definition-fabric.pbir.template` with `{{SEMANTIC_MODEL_ID}}` replaced by the ID of the model you just
   created, and each file under `definition/`. The Fabric API takes a `byConnection` reference only; the
   `definition.pbir` in the folder uses `byPath` for Desktop.

Both answer 201, or 202 with a `Location` to poll.

## Way C: by hand in the portal

1. On the Lakehouse: New semantic model. Name: `Scenario Lab`. Storage mode Direct Lake. Select the 37 tables listed
   in `MODEL_TABLES` in `tools/fabric_spec.py`. Leave the four `thermal_*` tables out if they exist. Confirm.
2. Open the model, Manage relationships. Add the 30 relationships of `MODEL_RELATIONSHIPS`, all single direction.
   These carry the report:

   | From | To | Cardinality |
   |---|---|---|
   | `study_summary.study_id`, `study_ranking.study_id` | `study.study_id` | many to one |
   | `study_ranking.plan_id` | `plan_candidate.plan_id` | many to one |
   | `case_cost.study_case_id`, `case_screening.study_case_id`, `case_evidence.study_case_id` | `study_ranking.study_case_id` | one row to one row; filter from `study_ranking` |
   | `case_profile_prediction` and `replay_profile`: `study_id`, `plan_id`, `segment_id`, `interval_index` | `study`, `plan_candidate`, `ref_segment`, `ref_interval` | many to one |
   | `case_interval_cost`: `study_id`, `plan_id`, `interval_index` | `study`, `plan_candidate`, `ref_interval` | many to one |
   | `ref_study_criterion.segment_id` | `ref_segment.segment_id` | many to one |
   | `cost_plan_month.month_id` | `ref_month.month_id` | many to one |

   Do **not** relate `case_profile_prediction` or `replay_profile` to `case_cost`, `case_interval_cost` or
   `study_ranking`. If Power BI proposes such a relationship, decline it.
3. Add the measures. Each is one line of DAX in `MEASURES` in `tools/fabric_spec.py`, with its description. Keep the
   names: the wording is part of the lab. Two of them are text on purpose:
   `Solver-checked = "not performed"` and `Engineer-reviewed = "not performed"`. The two headrooms are two measures,
   `Drop headroom (kPa)` and `Temperature headroom (degC)`; do not add a measure that combines them.
4. Set every numeric column's default summarization to None, so that a table visual lists values. Hide the key
   columns of the profile and cost tables (`HIDDEN_COLUMNS`), so that a visual takes its study, plan and segment
   from the dimensions.
5. New report on the model. Six pages:

   | Page | Put on it |
   |---|---|
   | Decision | A text box with the question "Can a good summer plan still work in winter?" and the notice below. A slicer on `study[study_id]`. Cards: Eligible candidates, Flagged candidates, Rejected candidates, Replays asked for, Lowest eligible cost (CU). A table of `study_summary`. A table of the shortlist: `study[study_id]`, `plan_candidate[plan_id]` and the columns of `study_ranking`, filtered to `in_shortlist` is true |
   | Scorecards | The slicer. Two tables by `plan_candidate[plan_id]`, filtered to the shortlist: delivery and cost (Shortlist role, Status, Delivered volume, Target volume, Hours to target, Throughput, Electricity (kWh), DRA (L), Electricity cost, DRA cost, Total variable cost (CU), Cost per m3, Modeled difference vs reference (CU)); margins and evidence (Shortlist role, Status, Reason, Drop headroom (kPa), Temperature headroom (degC), Margin gained, Margin traded away, Screened by, Evidence class, Solver-checked, Engineer-reviewed). The Finance line in the text box |
   | Cost | The slicer. A clustered bar chart: `plan_candidate[plan_id]` by Electricity cost (CU) and DRA cost (CU), filtered to the shortlist. A table of `price_consumption_effect`. A matrix: `cost_plan_month[plan_basis]` by `ref_month[month_id]`, Modeled variable cost (CU) |
   | Engineering evidence | Slicers on `study[study_id]`, `plan_candidate[plan_id]` and `ref_segment[segment_id]`. **Two line charts, one for each unit**, both by `ref_interval[interval_label]`: the drop in kPa (Predicted segment drop, its band upper and lower, Replayed segment drop, Segment-drop study allowance), and the outlet temperature in °C (Predicted outlet temperature, its band upper and lower, Replayed outlet temperature, the two edges of the temperature study band). Tables of `case_screening` and `case_evidence`. The Engineering line in the text box. Make it a drill-through page on `study[study_id]` and `plan_candidate[plan_id]` |
   | Model and data | Tables of `model_version`, `model_metric` (with the family, case and row counts), `agreement_metric`, `split_manifest` |
   | Timing, checks and future inputs | Tables of `timing_stage`, `quality_check`, `ref_study_function`, `adapter_status`, `import_unknown` |

6. Give every visual a title and alt text. Never put the drop and the temperature on one axis: they have two units,
   so they have two charts. Put this text on every page:

   > Synthetic casebook. Study criteria are illustrative and are not operating limits. Costs are modeled energy and
   > chemical spend, not booked savings. Solver-checked: not performed. Engineer-reviewed: not performed. No status
   > authorizes an operation. Internal working material.

   and these two lines, word for word: the first in the text box of the Scorecards page, the second in the text box
   of the Engineering evidence page.

   > Finance: "This is modeled energy and chemical spend, not booked savings."
   >
   > Engineering: "A band reaching a study edge is a reason for review, not a clearance to operate."

## Check

- The Decision page lists nine studies. With `S04-WINTER-BASE` selected: 15 eligible, 20 flagged, 37 rejected, 4
  replays asked for, lowest eligible cost 21,221 CU, and **no value** in `delta_vs_reference_cu` for any row of
  the shortlist (nor in "Modeled difference vs reference (CU)" on the Scorecards page), because the reference plan
  is rejected in that study.
- Drill through from the row of `PM-A_DRA-2_DP-FLAT` to Engineering evidence and choose `SEG-3`: the drop chart
  shows the prediction under the allowance of 2,950 kPa, and the replay beside it.
- On the Scorecards page, `Total variable cost (CU)` of that plan is 21,221. Choose a segment on the evidence page
  and come back: it is still 21,221. If it has become a multiple, a profile table has been related to a cost table.

Next: `docs/32-manual-ontology.md`.
