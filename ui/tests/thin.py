"""Makes a small test fixture from a real run: `thin.py RUN_DIR OUT_DIR`.

Leaves out most rows and changes none. Keeps the first and last rows, and any around a moment the
interface marks: contact, a latch, a catch or a burn.
"""

import json
import sys
from pathlib import Path

run, out = Path(sys.argv[1]), Path(sys.argv[2])
d = json.loads((run / "run.json").read_text())
log = d["telemetry"]
n = len(log["time_s"])
keep = set(range(0, n, max(1, n // 150))) | {n - 2, n - 1}
MARKED = ("delta_v_m_s", "contact_force_n", "latched", "hooked", "locked", "pin_contact",
          "caged", "held", "wheels_down", "bridles_cut")  # fmt: skip
for name in MARKED:
    on = [bool(any(v) if isinstance(v, list) else v) for v in log.get(name, [])]
    changes = [i for i in range(n) if on and on[i] != (on[i - 1] if i else False)]
    keep |= {j for i in changes[:6] for j in (i - 1, i, i + 1) if 0 <= j < n}
d["telemetry"] = {k: [v[i] for i in sorted(keep)] for k, v in log.items()}
(out / f"{run.name}.json").write_text(json.dumps(d))
