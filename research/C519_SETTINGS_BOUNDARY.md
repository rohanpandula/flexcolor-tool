# C519 settings boundary

The scanner-FFF render path has three distinct inputs:

- B4C3 supplies the raw scanner pixels.
- B4C7 supplies active geometry.
- The selected C519 `ImageSetting -> ImageCorrection` record controls the
  setting-specific color-correction and serializer-tail lookup tables.

Zeroing IFD0 RGB and preview payloads does not change the native output. That
proves those payloads are not render inputs; it does not prove that B4C3 alone
determines the rendered color.

For the captured original and selected settings, let S1 be the RGB16 buffer
immediately after demosaic and S2 the buffer after `CRawColorCorrection`. The
existing Python float32 correction algebra produces a rounded, clamped index
`I` for each component. The captured setting-specific 65,536-entry LUT `C`
then gives:

```text
S2[c] = C[I[c]]
```

This matches 0/2,880 components for both settings. The original captured `C`
is byte-for-byte equal to the currently bundled X5/949 LUT; the selected
setting uses a different LUT. The serializer-entry buffer equals S2, and each
channel's captured 16,384-entry tail LUT `G[c]` produces RGB8 as:

```text
RGB8[c] = G[c][S2[c] >> 2] >> 6
```

That also matches 0/2,880 components for both settings. The 16,384-entry tail
LUTs are downstream of color correction and cannot substitute for `C`.

These captures establish the stage boundary, not universal settings support.
The exact CLI admits the four oracle-proven X5/949 combinations formed by
FilmCurve 2/4 and Gamma 2.0/2.2; both cross-pairs also match 0/2,880 components.
A controlled C519-only Gamma 2.1 variant captures a distinct exact tail LUT
(`7c54f64cf2f5759fa7e9e1d19d81fd84d65c143ad69b38368fb9ed9007cfff29`)
and matches 0/2,880 at FilmCurve 2. It does not establish FilmCurve 4/Gamma 2.1
or a general LUT generator. Generating either LUT family from arbitrary C519
`ImageCorrection` values remains unresolved, so arbitrary negatives or settings
must continue to fail closed.

A one-field Gamma omission has the same native RGB8 output and complete captured
tail table as explicit Gamma 0.0 at FilmCurve 2. Its full table hash is
`ea3b3341939865b74a3b25ca0f1cb20b937809fa0179eb3bc03ecd99e8814a0f`;
both source spellings match 0/2,880. The table is non-monotone, so it is stored
as an exact raw capture rather than treated as a generated gamma curve. This
does not establish Gamma 0.0 with FilmCurve 4. Separately, an explicit
FilmCurve 0 / Gamma 2.2 raw-correction capture has the 65,536-word LUT at state
offset `0x6f0` with SHA-256
`7fcc155dd18bac34dc0ccaa1298282e568cfa14c1aec1f9dd9624bcafe42f8b4`.
It is byte-for-byte the existing FilmCurve-4 correction table, and the pure
Python CLI matches both explicit and omitted FilmCurve native TIFFs at 0/2,880.
This admits only Curve 0 / Gamma 2.2 (including omitted FilmCurve), not other
Curve-0 Gamma values.

An omitted root `CurrentIx` selects record 0, exactly as the parser's existing
fallback does. The C519-only native differential and pure-Python CLI both match
the record-0 native RGB8 reference at 0/2,880; this is a spelling/default proof,
not a claim that `CurrentIx` is semantically inert.
