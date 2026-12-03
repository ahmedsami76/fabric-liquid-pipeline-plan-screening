# The event templates: disabled, and why they are still here

Internal working material.

**No stream is needed for the workshop, and none exists.** The question is "Can a good summer plan still work in
winter?". It is answered by comparing steady-state options from files. Nothing in that needs a reading to arrive
while somebody watches.

Version 1 of this lab had an optional playback that sent synthetic readings through an eventstream into an
Eventhouse. Version 2 has **none of it**: no notebook that sends, no playback table, no Eventhouse, no eventstream,
no connection, no pinned client package, and no step or option for any of them in the runner. If something has to
move on screen, it is read from an invented file on disk: `docs/35-manual-thermal-illustration.md`.

## What is kept

Three files under `fabric/realtime/`, beside a note that says what they are:

| File | What it is | What keeps it inert |
|---|---|---|
| `event-schema.example.json` | An invented event schema: one reading for one directed segment, with a signed drop (upstream minus downstream, kPa of differential) and an outlet temperature | It is an example. No source produces it and nothing reads it. It has no field for an absolute or gauge pressure, a setting or a command |
| `eventhouse.template.kql` | A landing table, an ingestion mapping, a typed table and an update policy | Every command is commented out, so running the file runs nothing, and the update policy says `"IsEnabled": false` |
| `eventstream.template.json` | An eventstream with a destination mapping into the landing table | `"enabled": false`, no source, no stream, no input to the destination, and three markers that nothing fills in |

They are a pattern on paper, kept so that a later conversation about a one-way feed has something concrete to
point at. **Do not connect a source.**

## What guarantees that they stay inert

- The deployment runner has **no step and no option** for them. `fabric/manifest.json` lists them under
  `templates_not_deployed`, and lists no Eventhouse and no eventstream among its items.
- No notebook and no pipeline of the package refers to them. The package check refuses a notebook that reaches
  for a stream, a service or the network.
- `python tools/package_check.py` refuses the package if a command in the KQL template is uncommented, if the
  eventstream template is enabled, or if it gains a source, a stream or an input.
- The tests check each of those, and that nothing connects or runs on import.

## What would have to be decided before any of this became live

A template answers none of these. Each is a decision for somebody who is not this repository:

| Question | Who answers |
|---|---|
| Is there a planning question that a stream answers and a file does not? | Planning. For seasonal idea comparison there is none |
| Which source, exactly, and who owns it? | The owner of that source |
| May its data leave where it lives, to where, for how long, for whom? | Whoever is accountable for that data |
| Is the path one way by construction, and who has reviewed that? | Security and the owner of the source. Nothing in this lab writes back, and nothing must |
| What do the readings mean: tag naming, units, the orientation of a difference, time zone, quality codes, gaps? | The people who run the source. The invented schema guesses none of it |
| Who watches it, and what happens when it stops? | Operations. A demo has no answer to this |

Until every row has a name against it, the three files stay as they are.

## What a stream would never be for, here

Not for control, not for write-back, not for an alert that proposes an action, not for production drift
detection, and not for clearing a flag. A band reaching a study edge is a reason for review, not a clearance to
operate, and a live reading would not change that.
