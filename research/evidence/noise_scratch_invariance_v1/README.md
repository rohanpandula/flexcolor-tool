# Native noise scratch counterexample

These are retained September 5 native artifacts copied without modification
from the permanent oracle. `manifest.json` records each original path, byte
length, and uncompressed SHA-256. Gzip timestamps are zero.

The 514×58 filter descriptor belongs to a controlled synthetic 482×26 image
with the prefix Leica calibration XML temporarily removed. It is not evidence
for a calibrated scanner or a new public geometry.

The old instruction emulator placed independent scratch allocations adjacent.
The native kernel reads one uint16 just past a 4,480-byte allocation at
`0x701adfc9`; adjacency supplied the next allocation's previous output.
Independent simulated gaps reveal six changed noise samples and 23 changed
RGB8 components on this captured low-variance input. A zero gap agrees with
this one native capture; no constant native heap value follows.

`noise_gap_sensitivity.json.gz` retains the four independently simulated words
0, 1024, 32768, and 65535. Their disagreement counts against the native filter
are respectively 0, 6, 0, and 0. Each simulated case matched its explicit
fixed-word mathematical model on all 29,812 samples in the original campaign.

The production fix does not select a heap value. Only the final southeast
candidate for odd/odd outputs at `x % 32 == 15` can use that word. Its two
varying features are monotone in the word. Binary searches recover the exact
accepted interval across all 65,536 possible words. If membership can vary,
both candidate-included and candidate-excluded rounded means must agree;
otherwise rendering fails before writing output. The self-candidate guarantees
a positive denominator when the disputed candidate is excluded.

This integration retains all existing width and geometry guards. The existing
vector implementation stays in place. The historical scalar-comparison test
opts explicitly into adjacent-allocation behavior; it is not a native heap
independence claim. The research instruction emulator now defaults to separate
allocations with a specified poison word.

Reproduce the independent exhaustive interval and fail-closed CLI checks:

```sh
python3 -m pytest -q test_noise_scratch_invariance.py
```

The four acceptance tests enumerate every uint16 value at low, intermediate,
and near-saturated intensity. The CLI counterexample uses an already-admitted
42×26 geometry and must leave no destination file.
