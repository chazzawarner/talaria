# Editor discovery: a small read-only graph first

Status: **proposal for review, not implemented**. It follows the architecture's library-first boundary and does not add a scenario schema, simulator, solver or executable graph.

## What users can already do

| Evidence from the repository | Implication |
|---|---|
| [Make Your Own](make-your-own.md) and [Input Fields](scenario-fields.md) define YAML inputs and a plugin entry-point mechanism. | Editing parameters alone does not require a graph. An ordinary validated form or YAML is sufficient. |
| [Architecture](architecture.md) separates scenario, problem, independent checks, execution and records. Different problem schemas do not share one executable flight loop. | A uniform visual graph must not pretend these are interchangeable executable blocks. |
| [Open questions, navigation and campaigns](open-questions.md#navigation-and-campaigns) asks for evidence of two workflows that genuinely need configurable connections. | That evidence gate has not been demonstrated. Keep a visual discovery step separate. |
| The app's Problem and Craft views already present recorded data; [Verification](verification.md) distinguishes framework correctness from evidence about a problem. | The first graph should help navigate the data and evidence, not compute results or replace the existing views. |

## Proposed experiment: scenario-to-evidence map

In a later small UI change, behind a reviewable design decision, show a **read-only** map for the currently selected scenario or recorded run:

```
Selected scenario / schema     Source & assumptions
             │                        │
             └── Existing problem/record ── Verification receipts
                              │
                         Recorded result
                              │
                          Export / replay
```

The diagram illustrates information provenance, not runtime scheduling, routing, controls or causal order. In the editor concept:

- Use the existing scenario identifier, schema, description, source metadata and recorded version/manifest when present.
- Link nodes to the existing Problem, Craft, Results and record detail views. Clicking a node navigates; it does not change the underlying document.
- Label unrecorded, unsupported or absent fields as such. Do not infer a check result, silently fill fields, or claim that a node is a plugin when metadata only identifies a built-in problem.
- Treat recorded PASS, FAIL, blocked and not run distinctly, with accessible labels rather than colour alone.
- Render from a typed, read-only projection of known document fields. Keep YAML, schema validation and the saved record authoritative. Support both record formats through a presentation adapter; avoid changing records until the independent interchange work has established compatibility.
- No drag-to-connect, arbitrary custom code, graph-based execution, automated model selection, or hidden writes in this prototype.

## Discovery acceptance

Use existing synthetic, benchmark and civilian mission records, including one that intentionally fails, as fixture-only examples. No full simulation is required for these UI checks.

1. A reader unfamiliar with a recorded run can locate its input, provenance and observed result without manually opening repository paths.
2. Missing fields, unexecuted checks and intentional failure remain distinguishable from successful evidence.
3. The graph and current details display the same recorded values. A tampered or incomplete record is not presented as verified.
4. Old and current records either display correctly or give a clear unsupported-state message.
5. Keyboard navigation, narrow layouts and screen-reader labels remain usable. Rendering works headlessly; no simulation starts on opening the graph.
6. No changes to source files, solver configuration, records or results occur when viewing the graph.

## When to consider an actual editor

Collect two concrete user workflows that require interchangeable, independently typed stages or connections rather than parameter edits, and show how current YAML falls short. Agree on the intended user action, existing schema meaning, validation and error presentation first. If the experiment proves useful, propose separately a reversible round-trip editing design with a schema version, diagnostics, explicit save, and access boundaries. Do not build a generic graph engine merely because graphs look useful.

The catalogue and plugin acceptance checks can progress independently. This document is a decision aid; no editor implementation or new technical capability has been authorised by this proposal.
