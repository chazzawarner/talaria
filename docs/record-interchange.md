# Record interchange

The two original replay formats remain authoritative: `talaria.run/1` (landing) and
`talaria.record/1` (other problems). The app, replay, run JSON and manifest are unchanged.

Exports additionally contain `interchange.json` using `talaria.interchange/1`. This is a
read-only normalized **metadata** envelope for an already recorded result. It is not a
replacement for `run.json`, and is not a new input or replay schema. It identifies the
source schema, scenario, problem, outcome and recorded verdict; exposes the telemetry
row count, per-row shape and recognized unit suffixes; and includes the existing
manifest's provenance fields (unavailable fields are null).

```python
import json
from pathlib import Path

from talaria_lab.interchange import normalize_record

run = json.loads(Path("run.json").read_text())
meta = normalize_record(run)  # optional manifest dict as second argument
```

Consumers can read the accompanying CSV or original JSON without knowing which historical
schema produced it. The envelope does not resample, convert units, transform coordinates
or rerun physics. CSV headings keep the original convention (landing's east/north/up
versus generic components); `run.json` preserves the original arrays. Units inferred
from recognized column suffixes are marked `name_suffix`, not independently verified.
Other units are null. The scenario frame is copied if recorded; per-signal frames are
null because they cannot be inferred from the overall scenario. No calendar epoch or
time system is invented: `time_s` is elapsed simulation time and the manifest's
`created_utc` is the generation time, not a simulation epoch. This format is not CCSDS.

The normalized verdict retains the literal `reported_passed` and check counts.
It is `contradictory` if the record claims success with a failed check, `unverified`
if no checks exist, otherwise `passed` or `failed` according to the reported result.
These labels describe recorded evidence, not a fresh verification. Provenance digest
and other manifest values are copied; `provenance_verified` is always false.

Unknown schema versions, missing essential fields and malformed, nonfinite or
inconsistently shaped telemetry are rejected, and `talaria export` then writes no zip. Empty telemetry is supported for
runs that stopped before simulation. Future changes to this envelope should preserve
these semantics or introduce a new version explicitly.
