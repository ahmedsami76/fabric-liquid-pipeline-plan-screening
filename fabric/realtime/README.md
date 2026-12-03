# Event templates: disabled, and not deployed

**No stream is needed for the workshop, and none exists.** The lab is a batch of steady-state studies. If something has to
be played on screen, it is read from an invented file on disk: that is what the optional thermal illustration does
(`docs/35-manual-thermal-illustration.md`).

The three files beside this one are a pattern on paper, kept so that a later conversation about a one-way feed has
something concrete to point at. **Do not connect a source.**

| File | What it is | What keeps it inert |
|---|---|---|
| `event-schema.example.json` | An invented event schema: one reading for one directed segment | It is an example. No source produces it and nothing reads it |
| `eventhouse.template.kql` | A landing table, an ingestion mapping, a typed table and an update policy | Every command is commented out, and the update policy says `"IsEnabled": false` |
| `eventstream.template.json` | An eventstream with a destination mapping into the landing table | `"enabled": false`, no source, no stream, no input to the destination, and markers that nothing fills in |

What the package guarantees about them:

- The deployment runner has **no step and no option** for any of them. `fabric/manifest.json` lists them under `templates_not_deployed`.
- No notebook and no pipeline of the package refers to them, and no item the package creates is an Eventhouse or an eventstream.
- A test fails if a command is uncommented, a source or a stream is added, a marker is filled in, or the runner learns a step for them.

Making any of this live would be new work: a named source, an approval for it, a data-handling decision and a review of the
one-way path. A template is none of these. The schema is one way only by design: into an Eventhouse. Nothing in it is read
back, and nothing in the lab sends anything to any equipment.

Internal working material. Nothing here has been executed.
