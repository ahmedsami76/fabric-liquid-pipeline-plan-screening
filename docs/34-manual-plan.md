# Manual deployment 5: the cost plan in a Plan item (preview)

Internal working material, for an **authorized installation only**. An opt-in extra: the ten-minute story does
not need it.

The lab has a cost side: modeled electricity and DRA for each planning period. A Plan item puts that where a
finance partner works: a sheet with the modeled cost by period, a column of their own for a budget, and the
variance between the two.

**What it is for:** setting a budget beside a modeled cost, and seeing what extra engineering margin costs.
**What it is not:** a forecast, a savings case, a return, or a way to change anything in the lab. "This is modeled
energy and chemical spend, not booked savings." The plan's writeback holds planning inputs only. Nothing reads it
back into screening, and nothing points at operations.

Plan in Fabric IQ is a **preview** feature. **Not executed: nobody has followed these steps.** The runner would
create the Plan item; **the sheet is built by hand**, because the definition format had no complete published
example to write one from.

## Before you start

- Tenant settings, by a Fabric administrator: *Users can create Plan (preview) items*; *Allow XMLA endpoints and
  Analyze in Excel with on-premises semantic models*; *Embed content in apps*.
- On the capacity: XMLA endpoint set to Read Only or Read Write.
- A capacity that supports XMLA endpoints. Microsoft's limitations page says that Power BI Pro, Premium Per User
  and lower-capacity SKUs without XMLA endpoints are not supported for Plan.
- **Region: check Microsoft's page yourself.** Its Plan regions page, as fetched on 2 December 2026 (last updated
  31 August 2026), says planning is available in all Fabric supported regions. Version 2.0.0 of this repository
  carried an older list of unsupported regions, among them East US, East US 2 and South Central US, and its runner
  blocked `p3.plan` on them. That list was stale, and since 2.0.1 the runner keeps none: where a Plan item cannot
  be created, Fabric says so and the step reports its words.
- The semantic model `Scenario Lab` (`docs/31`).

## 1. Create the Plan item

```bash
python tools/deploy.py plan --allow-preview plan
python tools/deploy.py apply --approve DIGEST --allow-preview plan --confirm p3.tenant-settings
```

or in the workspace: New item, Plan (preview), name `ScenarioLabPlan`.

Fabric creates a SQL database beside the Plan item for its own writeback. `reset-preview` lists it as "made by
Fabric beside one of the package's items".

## 2. Connect it to the semantic model

Open `ScenarioLabPlan`. Connect it to the semantic model `Scenario Lab`. A Plan item connects to one model.

## 3. Build the planning sheet

Create a planning sheet named `Variable cost plan` with:

| Part | Field |
|---|---|
| Rows | `cost_plan_month[cost_line]` (Electricity, DRA) |
| Columns | `ref_month[month_id]` (P01 to P12) |
| Values | the measure `Modeled cost, lowest cost eligible (CU)` |
| A second measure | `Modeled cost, higher margin alternative (CU)` |
| A calculated column | `Modeled cost of extra margin (CU)`, or the difference of the two in the sheet |

Then, in the sheet:

1. Add an **input column** named `Budget (CU)`. Leave it empty: it is the finance partner's to fill.
2. Add a **variance** between `Budget (CU)` and `Modeled cost, lowest cost eligible (CU)`.
3. Add row totals and a grand total.
4. Add two **scenarios** and name them for what they are: `Tariff as declared` and `Winter tariff plus 10 percent`.
   In the second, raise the winter periods' electricity row by 10 percent as a planning adjustment. This is a
   what-if on the sheet; it does not change the lab's tariff or any table.
5. Set the writeback destination to the SQL database that Fabric created beside the Plan item. Save.

Title the sheet, in its header or a text field:

> Modeled variable cost for a synthetic casebook: electricity and DRA only, one study day carried into thirty.
> Not a forecast, not a budget, not savings. Capital cost is outside the comparison.

## 4. What you should see

With the shipped casebook, for one period of thirty study days:

| | Summer period (P04 to P09) | Winter period (P01 to P03, P10 to P12) |
|---|---|---|
| Modeled cost, lowest cost eligible | 459,868 CU | 636,637 CU |
| Modeled cost, higher margin alternative | 466,297 CU | 663,215 CU |
| Modeled cost of extra margin | +6,430 CU | +26,578 CU |
| `Modeled variable cost (CU)` where `plan_basis` is "reference plan" | 497,005 CU | **none** |

Twelve periods: about 6.58 million CU for the lowest-cost eligible plans and 6.78 million CU for the higher-margin
alternatives. The reference plan has a modeled cost in the summer periods and **none in the winter periods**: it is
rejected in the winter study, and the lab shows no cost for a plan that does not qualify. That empty cell is the
finding, and it is why there is no figure for "the summer plan all year".

What the extra margin buys is not on the sheet, because it is not money. In the winter study the alternative
gains 201 kPa of drop headroom and gives up 0.4 °C of temperature headroom. Whether that is worth 26,578 CU for a
period is an engineering judgment.

## 5. Keep what Fabric wrote

```bash
python tools/read_item_definition.py Plan
```

writes the Plan item's definition under `.deploy/<suffix>/definitions/Plan/`. It reads only. Keep that folder with
your findings: it is what a later version of the runner would need to create the sheet unattended.

## Three sentences for the room

- "This is the modeled cost, by period, of the cheapest plan that still qualifies in each season. It is modeled
  energy and chemical spend, not booked savings."
- "This column is what more margin costs. Whether it is worth it is an engineering judgment, not a number on this
  sheet."
- "Your budget goes here. It stays in the plan's own database. Nothing in the lab reads it."

Next: `docs/35-manual-thermal-illustration.md` (optional).
