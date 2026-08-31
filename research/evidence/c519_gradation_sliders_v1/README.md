# Selected-C519 GradationSliders native evidence

This bundle preserves a controlled six-cell FlexColor 4.8.9 campaign for the
40x24 B4C3 path. The cells vary only the selected C519 `ApplySliders` and
strict three-integer `GradationSliders` values: missing baseline, explicit gate
control, zero, and +10 on each axis.

All six cells produced the same native RGB16 TIFF, the same three captured RGB
stages, and the same three 16,384-entry serializer LUTs. The reference, chain,
and LUT hooks produced byte-identical TIFFs for every cell. This classifies
these slider values as inert for this exact advertised cell; it does not claim
that arbitrary slider values, profiles, or geometries are inert.

The six exact FFF sources are retained losslessly with deterministic gzip
compression. One complete baseline plus five C519 allocation replacements
reconstruct every source bit-for-bit without repeating the common scanner data.
Identical TIFF, chain, and LUT captures are content-deduplicated: `session.json`
maps all 18 logical runs to the three canonical blobs and pins every original
capture and run-log hash. Hook DLLs and noisy Wine logs are not stored; their
hashes and successful-attempt provenance are pinned in the session metadata.

Verify source semantics, bundle hashes, all logical capture mappings, TIFF
structure, three stage identities, hook transparency, serializer tail replay,
and the final DLL/prefix cleanup proof using only Python's standard library:

```sh
python3 research/evidence/c519_gradation_sliders_v1/verify.py
```

Wine/FlexColor is not used by the verifier or production code.
