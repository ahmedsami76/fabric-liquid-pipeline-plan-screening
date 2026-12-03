# Manual deployment 3: the ontology (preview)

Internal working material, for an **authorized installation only**. An opt-in extra: the ten-minute story does
not need it.

`ScenarioLabOntology` gives the lab's tables meaning that can be followed. A screening result *has its least drop
headroom on* a directed segment; a segment *leaves* one station and *reaches* the next; a pump-mix class *runs
units at* stations; an evidence record *is evidence for* a candidate of a study; an unknown *is unknown about* a
file contract. The numbers stay in the semantic model. The ontology is what lets a question like "what limits
this plan, and on which segment?" be answered by following relationships instead of by guessing joins.

It also carries the lab's vocabulary where a person or an agent will read it: a `Segment` is directed and a drop
on it is upstream minus downstream; a `StudyCriterion` is illustrative and is not an operating limit; a
`LedgerCost` is modeled spend, not booked savings; an `EvidenceRecord` never says solver-checked.

Ontology in Fabric IQ is a **preview** feature. **Not executed: nobody has followed these steps or run the
runner's step for it.**

## Before you start

A Fabric administrator turns on, in the admin portal's tenant settings, for you or a group you are in:

- Enable Ontology item (preview)
- Users can create Graph (preview)

The names are as Microsoft's documentation gave them on 1 December 2026. A setting can take some minutes to apply.
Do `docs/30-manual-core.md` first: the ontology binds to tables that must exist.

## Way A: let the runner do it

```bash
python tools/deploy.py plan --allow-preview ontology
python tools/deploy.py apply --approve DIGEST --allow-preview ontology --confirm p3.tenant-settings
```

It creates an empty ontology (Fabric creates it in the current, definition-based experience) and then writes the
definition under `fabric/ontology/definition/`, with your workspace's and Lakehouse's IDs filled in.

## Way B: by hand in the portal

`fabric/ontology/ontology.json` lists what to build: 22 entity types and 25 relationships.

1. In the workspace: New item, Ontology (preview). Name: `ScenarioLabOntology`.
2. For each entity type in the table below: add the entity type, bind it to its table in `ScenarioLabLH`, choose its
   key, and add the properties that `ontology.json` lists (each property is the column of the same name, in
   camelCase).

   | Entity type | Table | Key |
   |---|---|---|
   | Line | `ref_line` | lineId |
   | Station | `ref_station` | stationId |
   | PumpUnit | `ref_pump_unit` | pumpUnitId |
   | Segment | `ref_segment` | segmentId |
   | StudyCriterion | `ref_study_criterion` | criterionId |
   | StudyFunction | `ref_study_function` | functionId |
   | Season | `ref_season` | seasonId |
   | Tariff | `ref_tariff` | tariffId |
   | ScenarioFamily | `scenario_family` | familyId |
   | PumpMixClass | `ref_pump_mix` | pumpMixId |
   | DraClass | `ref_dra_class` | draId |
   | DeliveryProfile | `ref_delivery_profile` | profileId |
   | CandidatePlan | `plan_candidate` | planId |
   | Study | `study` | studyId |
   | StudyOutcome | `study_summary` | studyId |
   | StudyCandidate | `study_ranking` | studyCaseId |
   | LedgerCost | `case_cost` | studyCaseId |
   | ScreeningResult | `case_screening` | studyCaseId |
   | EvidenceRecord | `case_evidence` | studyCaseId |
   | ModelVersion | `model_version` | modelVersionId |
   | FileContract | `adapter_status` | adapter |
   | ImportUnknown | `import_unknown` | unknownId |

   No entity type is bound to a profile table, to a `thermal_*` table, or to anything outside the Lakehouse.

3. Add the relationships of `ontology.json`. The ones the demo uses:

   | Relationship | From | To | Joined on |
   |---|---|---|---|
   | isCandidateOf | StudyCandidate | Study | `study_id` |
   | evaluatesPlan | StudyCandidate | CandidatePlan | `plan_id` |
   | comparesAgainst | Study | CandidatePlan | `reference_plan_id` |
   | isLedgerCostOf | LedgerCost | StudyCandidate | `study_case_id` |
   | screens | ScreeningResult | StudyCandidate | `study_case_id` |
   | hasLeastDropHeadroomOn | ScreeningResult | Segment | `drop_segment_id` |
   | hasLeastTemperatureHeadroomOn | ScreeningResult | Segment | `temperature_segment_id` |
   | isEvidenceFor | EvidenceRecord | StudyCandidate | `study_case_id` |
   | leavesStation, reachesStation | Segment | Station | `from_station_id`, `to_station_id` |
   | appliesOn | StudyCriterion | Segment | `segment_id` |
   | usesPumpMix, usesDra, usesDeliveryProfile | CandidatePlan | PumpMixClass, DraClass, DeliveryProfile | the class IDs |
   | runsUnitsAt | PumpMixClass | Station | through the table `ref_pump_mix_station` |
   | isInstalledAt | PumpUnit | Station | `station_id` |
   | isUnknownAbout | ImportUnknown | FileContract | `adapter` |

   The two headroom relationships are separate on purpose. A drop headroom is in kPa and a temperature headroom
   in degrees C, and nothing in the ontology joins them into one.

A shortcut that may save the typing: on the semantic model `Scenario Lab`, the portal offers to generate an ontology
from a semantic model. What it generates will have the model's table names as entity types; rename them to the
names above, or the data agent's instructions and the question bank will not match.

## What is not in the definition, and why

No rules, no metrics and no time series. There was no proven syntax to write them from, and a wrong guess would be
worse than a gap. The lab's rules live where they can be read and tested: in `scenario_lab/screening.py`, in the
semantic model's measure descriptions, and in the data agent's instructions. If you add rules in the portal, four
are worth having, as statements for people and agents to read:

- *An eligible StudyCandidate is worth an approved solver study. It is not approved, and no status authorizes an
  operation.*
- *A flagged StudyCandidate is not cleared by its predicted profile, and a replay never upgrades a status.*
- *When a Study's reference plan is not eligible, no cost difference against it exists.*
- *A drop on a Segment is a difference. No pressure at a Station follows from it.*

## Show its value in two minutes

Ask the same question twice: of the semantic model alone, then with the ontology.

> "On which segment does the winter reference plan have its least drop headroom?"

Without the ontology an agent has to find the right table and the right two columns, and to know that a headroom
belongs to a segment and not to a station. With it, the path is named: Study `S04-WINTER-BASE` *comparesAgainst*
a CandidatePlan; that plan's StudyCandidate in that Study has a ScreeningResult that *hasLeastDropHeadroomOn*
Segment `SEG-2`, which *leavesStation* `ST-02` and *reachesStation* `ST-03`. The expected answers of the four
relationship questions are in `fabric/data-agent/question-bank.md`, questions 9 to 12.

Next: `docs/33-manual-data-agent.md`.
