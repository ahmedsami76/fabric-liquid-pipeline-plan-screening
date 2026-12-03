# The line view

Internal working material. The third local view: `out/views/line.html`, written by `python lab.py run` beside the
planner view and the engineering view.

**What it is.** The lab's one invented line, drawn as a schematic in three dimensions, with **one plan under two
studies**: one drawing above the other, the same stations in the same places. It is drawn from the tables of a
finished run and from nothing else.

**What it is not.** It is a picture of a study, not of an asset. It is not a map and not a twin of anything.
Nothing in it is connected to a source, a stream or a machine; nothing in it moves by itself; and nothing it shows
authorizes an operation.

## What you see

| On the page | It shows | Read from |
|---|---|---|
| Four pump stations and a delivery point, in order | The line. Stations are placed by their order and by nothing else | `ref_station`, `ref_segment` |
| Three pump units at each station | **Running** in this plan (blue), **installed and not run** by it (grey), or **unavailable** in this study (a dashed outline) | `ref_pump_unit`, `ref_pump_mix_station`, and the study's planned unavailability |
| Four directed segments, with arrows on the ground | Each segment marked with a **class**: a mark, a colour and the headroom as a number | `case_profile_prediction`, `ref_study_criterion` |
| A tag with a heavier frame | The segment with the least headroom of the whole study day, as the screen wrote it | `case_screening` |
| Beside each drawing | The status of the plan in that study **with its reason**, the modeled cost, the two least headrooms each in its own unit, what the study assumes, the evidence class | `case_screening`, `case_cost`, `case_evidence`, `study` |
| "The study day", below | One row for each segment and one column for each interval; the ledger of the interval drawn; the drawing in numbers; the units at each station; the whole day as a table | `case_interval_cost`, and the same tables again |

The segments are marked by **one quantity at a time**: drop headroom in kPa of differential, or temperature
headroom in °C. There is no third choice that mixes them, and nothing on the page adds the two, ranks one against
the other or puts them on one scale. A segment drop is upstream minus downstream on a directed segment. No absolute
or gauge pressure is modeled at any station, and none is drawn.

## The classes

A class says how the prediction of one segment in one interval stands against one study criterion. The comparisons
are the screen's own (`scenario_lab/screening.py`), made for each point instead of once for the whole profile.

| Mark | Class | Means | The screen's word |
|---|---|---|---|
| ✓ | inside | Inside the study criterion, with room for the error band | inside |
| ! | band reaches the edge | The error band reaches the study criterion: a reason for review. The prediction itself may be on either side | touching |
| ✕ | beyond | With its error band, wholly beyond the study criterion | outside |
| – | no class | See below | |

**A class is not a status.** The status of a candidate is the screen's. It also depends on delivery, on
availability, on coverage and on replays, and the page writes it beside each drawing with its reason. A plan whose
four segments are all inside can still be flagged or rejected, and the text beside the drawing says why.

Two kinds of prediction are **drawn without a class**, in grey, with the reason written beside them:

- **Outside coverage.** The inputs of the study are outside what the model was trained on. The screen does not
  rely on such a prediction to clear a case or to condemn one, so the drawing does not colour it.
- **The plan cannot be run as written.** It asks for a pump unit that the study takes away. Its prediction
  describes a plan the study does not have.

## The controls

| Control | Does |
|---|---|
| Plan | One of the 72 candidates, the same in both drawings. The list says the plan's status in A and in B |
| Plans these two studies name | The reference plan, the lowest-cost eligible plan of each study, the higher-margin alternative of B |
| Study A, Study B | Any two of the nine studies. The page opens with the summer study above the winter study |
| Mark the segments by | Drop headroom, or temperature headroom |
| Interval of the study day | One of the 24 intervals. "Least in A" and "Least in B" go to the interval of the least headroom of that drawing, for the quantity shown |
| The drawing | At an angle, from the side, from above; larger, smaller |
| Dragging a drawing | Turns both. With Shift held, moves them |
| Keyboard, with a drawing in focus | Arrow keys turn; Shift with an arrow key moves; `+` and `−` change the size; `0` puts it back |
| A cell of the study day | Draws that interval |

Moving the interval reads another hour of the same finished study. For a plan that delivers evenly through the
window, the 24 intervals have the same drops and temperatures by construction: every interval is an independent
steady-state slice at the same flow. What changes from hour to hour for such a plan is the tariff, and with it the
electricity cost of the interval, shown below the drawing. For a plan that shifts volume into the night or into
the day, the classes change through the day as well.

## Addresses for a presenter

The page writes what it shows into the last part of its own address, so a state can be opened directly. Nothing
is sent anywhere: the part after `#` never leaves the browser.

| Open | Shows |
|---|---|
| `line.html` | The reference plan. Summer above: eligible, four segments inside. Winter below: rejected. SEG-2 is beyond the allowance by 281 kPa and SEG-3 by 239; on SEG-1 and SEG-4 the band reaches the edge |
| `line.html#q=temperature_c` | The same plan by temperature headroom: inside on every segment in both studies. The plan fails on the drop, not on the temperature |
| `line.html#plan=PM-A_DRA-2_DP-NIGHT` | The plan that was flagged and then rejected by its replay. In winter at 00:00 the band reaches the allowance on SEG-2 and SEG-3, at +63 and +41 kPa |
| `line.html#plan=PM-A_DRA-2_DP-NIGHT&q=temperature_c&t=10` | The same plan by day. At 10:00 the band reaches the lower edge on SEG-4, at +0.2 °C. By night the drop is tight; by day the temperature is |
| `line.html#b=S02-TARIFF-ONLY` | A tariff-only change: the two drawings are the same, and the page says that only the tariff differs |
| `line.html#a=S04-WINTER-BASE&b=S09-PLANNED-OUTAGE&plan=PM-E_DRA-2_DP-FLAT` | A planned unavailability as a study input: Station 1 "asks for 3, 2 can run", and the segments carry no class |
| `line.html#a=S04-WINTER-BASE&b=S06-OUT-OF-RANGE&plan=PM-A_DRA-2_DP-FLAT` | Outside coverage: the segments carry no class |

## What decides what is drawn

Two files, with the work split on purpose:

- `scenario_lab/lineview.py` decides. It reads the tables and writes what the page holds: the class of every
  point for each quantity, the units of every station for every study and pump-mix class, which candidates carry
  no class and why. It is ordinary Python and it is tested.
- `scenario_lab/assets/line.js` draws. It has a small projection of its own onto SVG: no library, no network, no
  map, no clock. The only arithmetic it does on a study value is a headroom for display, the criterion minus the
  value shown, so that the three numbers of a row add up on the page.

What is the same for two studies is written once. A study that changes only the tariff has the hydraulics of the
study it was made from, so the two point at the same profile: 384 profiles stand behind the 648 candidates of the
shipped casebook. The page is one file of about 0.9 MB.

What the tests hold (`tests/test_lab.py`, class `LineView`):

- For all 648 candidates and both quantities, the classes of a profile, taken together, are the standing the
  screen wrote into `case_screening` for the same profile.
- An eligible candidate has no point that reaches an edge or is beyond one.
- A plan is short of a unit exactly where the screen says `pump_unit_unavailable`.
- Every value on the page reads back as its table has it, to the precision shown.
- The scene holds an order of stations and nothing else: no coordinate, no length, no height.
- The page has a table for everything drawn, a label for every control, and nothing that runs on a timer.

## What it leaves out, on purpose

- **Scale, distance and height.** None is modeled. The stand-in has no elevation profile, so the line is drawn
  flat, and every station is one step from the next.
- **A map.** A map needs a route, and there is no route: the line is invented. Putting an invented line on a real
  map would make it look like a place.
- **Road and rail.** Nothing in the casebook describes transport other than the line, so there is nothing to
  draw it from.
- **Pressures at stations.** The lab predicts a drop across a directed segment. It does not say what the pressure
  at either end is, and the drawing shows none.
- **Flow as motion.** Arrows give the direction. Nothing animates, because nothing here is live.
- **Which unit is out.** A planned unavailability is a number of units at a station. The drawing marks the last
  ones; that is a drawing convention, and the page says so.
- **The replay.** The drawing shows the prediction with its band. What a replay said is in the status and its
  reason; the engineering view has the overlay.

## State of evidence

- **Measured locally:** the payload and its eleven tests, on both Python pairings. The page was opened in a headless
  Chromium in light and in dark, at three widths, and was turned, resized, moved and driven from the keyboard by a
  script: no console error and no network request. `docs/25-validation-log.md` has the entry.
- **Not tested:** any other browser, a touch screen, a screen reader, a high-contrast setting, printing. The
  shapes were looked at by the author, not reviewed by anyone who draws stations for a living.
- **Not executed:** anything in Fabric. See below.

## In Fabric: not in this version

**Not executed, and not built.** The Fabric package has no item for the line view; the Power BI report stands in
there, as it does for the other two views. That is a decision, not an oversight: the core installation has not
run on a tenant yet, and it should run once before anything is added to it.

What a hosted version would start from: every table the page draws from is one that the core installation writes
to the Lakehouse under the same name (twelve are read by `lineview.py`; the studies, the criteria and the run's
versions come from tables the other two pages read as well), and `lineview.py` is in the wheel with
the rest of the library. How it would be hosted, by whom it could be opened and what that needs from the tenant are open
questions with their own approval. None of them has been tried.
