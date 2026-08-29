# GSD milestone: universal FlexColor-compatible negative rendering

## Outcome

Extend the proven small-fixture scanner-FFF renderer into a practical,
pure-Python CLI for real, full-resolution FlexColor scanner files. Every
advertised input cell must produce decoded RGB8 that is bit-for-bit identical
to FlexColor 4.8.9. Wine and FlexColor are reference-oracle tools only and must
never become runtime dependencies.

The current implementation is a narrow exact baseline, not universal support.
It matches small C519-aware synthetic native TIFFs, one 320×240 native cell,
one genuine 640×480 full-source cell, and one synthetic 1024×1024 full-source
chart at zero difference, but it admits only eight active geometries and a
small captured FilmCurve/Gamma tuple set. The two full-source geometries are
restricted to their proven FilmCurve 2/Gamma 2.2 pair.
A known pointer-dependent 80x48 input is correctly rejected.

## Proven C519 semantic endpoint

Native differential captures prove that the selected C519 record affects the
current save path. `FilmCurve` selects the exact 65,536-entry LUT consumed by
raw color correction between demosaic and serializer entry. `Gamma` separately
selects the exact three-channel, 16,384-entry serializer-tail LUT. The tail is:

```text
corrected RGB16 >> 2 -> channel Gamma LUT -> >> 6 -> RGB8
```

Isolated changes establish the attribution: changing only `FilmCurve` changes
the post-correction buffer but not the tail LUT, while changing only `Gamma`
leaves the post-correction buffer unchanged and changes the tail LUT. The
FilmCurve 2/Gamma 2.2 and FilmCurve 4/Gamma 2.0 native outputs differ in
622/2,880 decoded RGB8 components. The Python exact path now consumes the
captured LUT family selected independently by each value. The two cross-pairs,
FilmCurve 4/Gamma 2.2 and FilmCurve 2/Gamma 2.0, also match at 0/2,880.
A controlled selected-setting Gamma 2.1 capture has its own exact tail-LUT
hash and also matches at 0/2,880 with FilmCurve 2. A controlled Gamma omission
and explicit Gamma 0.0 control produce the same full captured tail table
(`ea3b3341939865b74a3b25ca0f1cb20b937809fa0179eb3bc03ecd99e8814a0f`)
and match at 0/2,880 with FilmCurve 2.

This proof is deliberately narrow. It covers the four cross-product combinations
of FilmCurve 2/4 and Gamma 2.0/2.2, plus FilmCurve 2/Gamma 2.1 and 2/0.0
(including an omitted Gamma), and FilmCurve 0/Gamma 2.2 (including an omitted
FilmCurve). The Curve-0 correction capture is byte-identical to Curve 4; it
does not establish the FilmCurve 4/Gamma 2.1 or 0.0 cross-pairs, arbitrary C519
fields, film recipes, or LUT generation. Continue differential experiments for
the remaining settings, and fail closed outside the admitted values. Do not use
`flexcolor.render.apply_profile` as an exact bridge: that legacy path documents
representative/approximate LUT behavior.

An omitted root `CurrentIx` selects record 0. The parser already implements that
fallback; a C519-only native differential and the pure-Python CLI both match the
record-0 reference at 0/2,880.

## Non-negotiable gates

1. Exact support is admitted only after the pure-Python CLI and its matching
   native reference pass `flexcolor compare` with exit zero, `0/N` differing
   decoded RGB8 components, and maximum delta `0`.
2. Stage hashes, visual similarity, or a successful file write are supporting
   evidence, never an exactness gate.
3. No approximate demosaic, synthetic RGB-to-Bayer conversion, or plausible
   fallback may enter the exact scanner path. Unsupported cells fail closed.
4. All Wine operations are serialized through one oracle owner. Kill only
   processes scoped to the exact FlexColor prefix.
5. After every oracle run, including failure, restore with:

   `FC_SOURCE_PATH='C:\valid.fff' python3 research/b127_build_forced_manager_f440.py --restore`

   Then require live FlexColor.dll SHA-256:

   `f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17`
6. Preserve all user changes, especially `research/b81_deep_trace.py`.
7. Scanner hardware is not required. Synthetic/native-oracle work continues
   when genuine samples are unavailable; sample-dependent cells are marked
   `BLOCKED_EXTERNAL` without stopping unrelated work.
8. Every completed slice receives an independent AI peer review through
   OpenCode using only `openrouter/z-ai/glm-5.2`, with no fallback model. The
   OpenRouter catalog has no `glm-5.2-flash` slug; never silently substitute
   GLM-5.3-Flash or another model.

## Requirements

- **ORC-01 Safe oracle:** one command builds fixtures, runs the scoped native
  oracle, captures stage/reference artifacts, always restores the DLL, verifies
  the DLL hash, and writes an input/reference/environment manifest.
- **SEM-01 Processed endpoint:** native differential tests prove which endpoint
  and settings produce FlexColor's visible negative rendering.
- **PTR-01 Pointer provenance:** recover the exact allocation/pointer dispatch
  rule or formally retain fail-closed rejection where the native result cannot
  be derived from file data.
- **NOI-01 Noise generalization:** replace width tables only with
  instruction-proven formulas validated across width residues, boundaries, and
  adversarial uint16 planes.
- **GEO-01 Geometry:** prove arbitrary practical dimensions, tile seams,
  margins, Bayer phase, orientation, and gain combinations cell by cell.
- **SET-01 Settings:** classify every observed C519 field as ignored, effective,
  or rejected, then implement each effective family exactly.
- **MOD-01 Scanner families:** inventory installed scanner/calibration profiles,
  identify genuinely distinct native paths, and implement each advertised
  family independently.
- **COR-01 Genuine corpus:** obtain license-permitted genuine color-negative FFF
  samples for every advertised model family. Absence blocks only that support
  claim.
- **PERF-01 Full-size operation:** benchmark real-size inputs, remove whole-image
  Python-object grids/copies where needed, and preserve exact output before and
  after every optimization.
- **INT-01 Support matrix:** publish a machine-readable matrix whose accepted
  cells each link to zero-difference evidence; all other cells reject.
- **ADP-01 RGB TIFF:** investigate FlexColor's separate raster-import endpoint.
  Never fabricate a Bayer mosaic from RGB data.
- **ADP-02 DNG/RAW:** treat RAW as an enumerated codec/camera matrix. Each format
  remains unsupported until its own native endpoint and zero comparison exist.
- **REL-01 Release:** installable pure-Python CLI, full tests, reproducible
  oracle instructions, truthful documentation, and no Wine runtime imports or
  subprocesses.

## Dependency graph and parallel lanes

```text
S01 Baseline checkpoint + safe serialized oracle
 |
 +--> S02 Semantic processed-endpoint proof
 +--> S03 Pointer provenance + width/noise instruction sweep
 +--> S04 Geometry, tiling, margins, phase, orientation, gains
 +--> S05 Genuine-sample acquisition [external, non-blocking]
 +--> S06 Full-size profiling and benchmark harness

S02 ------> S07 Exact effective-settings pipeline
S02 ------> S08 Scanner/profile inventory
S03+S04 --> S09 General scanner geometry implementation
S07+S08 --> S10 Per-family calibration/settings implementation
S06+S09 --> S11 Exact streaming/full-size optimization
S09+S10+S11 --> S12 Integrated supported-scanner matrix
S05+S12 --> S13 Genuine-FFF acceptance [external cells only]
S07+S12 --> S14 RGB TIFF endpoint feasibility/implementation
S07+S12 --> S15 DNG and enumerated RAW feasibility/implementation
S12+S13+S14+S15 --> S16 Final audit and release
```

After S01, run these independent lanes concurrently:

- **Lane A — native semantics:** S02, then S07 and S08.
- **Lane B — raw geometry:** S03 and S04, then S09.
- **Lane C — corpus/performance:** S05 and S06, then S11.

Wine execution itself stays serialized even when analysis and implementation
run in parallel. Research workers own isolated reports/corpora. One integration
worker owns public `flexcolor/`, tests, and README changes to avoid merge races.

## Autonomous failure behavior

- A native mismatch creates a diagnosis task beginning at the first divergent
  captured stage; it never becomes an approximation or an exact support claim.
- One blocked sample/model cell is recorded and skipped while runnable lanes
  continue.
- Failed verification receives at most two automatic repair attempts, then the
  affected slice pauses with artifacts intact.
- No automatic push. Parallel slice work happens in isolated worktrees and is
  merged only after host tests, zero comparisons, and the required peer review.

## Definition of done

The scanner-FFF goal is complete only when real, full-resolution samples across
the advertised support matrix pass the zero-difference gate and pointer-varying
cases either converge or reject deterministically. RGB TIFF, DNG, and other RAW
adapters are separate claims and cannot delay truthful release of a smaller
proven scanner-FFF matrix, but they cannot be advertised without their own
native zero-difference cells.
