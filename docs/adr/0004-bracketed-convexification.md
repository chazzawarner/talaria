# 4. Bracket the upper thrust bound; keep the lower one exact

**Accepted, 2026-12-23.** Derivation in [the mathematics](../math/pdg.md).

The published method approximates both thrust bounds about a full-thrust mass history. We use an
exponential cone for the lower bound, and a chord then tangents for the upper.

Gains: proof of infeasibility for the transcription, a fuel lower bound with every answer, and no
domain limit on the horizon. The fuel saving over the published form is grams, so that is not the
reason.

Cost: about three solves instead of one (roughly 40 ms against 12 ms), and a solver with
exponential cones. The published form stays available as `formulation: paper`.
