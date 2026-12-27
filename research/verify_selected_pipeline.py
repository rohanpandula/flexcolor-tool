"""Check saved C519 selections against native raw stages, curves and images.

Run the individual evidence verifiers separately for campaign provenance.
This offline check joins their retained source and output records by digest.
It never changes the public admission decision or executes native code.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import gzip
import io
import json
from pathlib import Path
import tempfile

import numpy as np
import tifffile

from flexcolor import scanner_render as render
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff
from research.build_c519_variants import c519_allocation, read_c519, replace_c519, sha256
from research.direct_color_recovery import selected_curve_graph
from research.direct_graph_audit import neutral


ROOT = Path(__file__).resolve().parent / "evidence"
SHAPE = (24, 40, 3)
# Each of these rejected inputs has a positive control in its own campaign.
# Changing just the indicated setting must reproduce the full control FFF.
ISOLATED = {
    ("threshold", "threshold-0"): ("Threshold", 128, "threshold-128"),
    ("threshold", "threshold-65535"): ("Threshold", 128, "threshold-128"),
    ("metadata", "m0-colormodel-1"): ("ColorModel", 0, "m0-colormodel-0"),
    ("metadata", "m1-colormodel-1"): ("ColorModel", 0, "m1-colormodel-0"),
    ("metadata", "m1-stream-0"): ("streamableVersion", 11, "m1-stream-11"),
    ("metadata", "m1-stream-10"): ("streamableVersion", 11, "m1-stream-11"),
    ("metadata", "m1-stream-12"): ("streamableVersion", 11, "m1-stream-11"),
}


def checked(data, expected):
    actual = sha256(data)
    if actual != expected:
        raise ValueError(f"evidence SHA-256 mismatch: {actual} != {expected}")
    return data


def member(bundle, name):
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    record = (manifest.get("files") or manifest["artifacts"])[name]
    encoded = (bundle / name).read_bytes()
    checked(encoded, record.get("stored_sha256") or record["gzip_sha256"])
    raw = gzip.decompress(encoded) if name.endswith(".gz") else encoded
    return checked(raw, record.get("original_sha256") or record["raw_sha256"])


def source_bytes(bundle, base, label, expected):
    data = member(bundle, base + ".fff.gz")
    if label != base:
        offset, length = c519_allocation(data)
        replacement = member(bundle, label + ".c519.gz")
        if len(replacement) != length:
            raise ValueError(f"incorrect C519 allocation in {label}")
        data = data[:offset] + replacement + data[offset + length:]
    return checked(data, expected)


@dataclass(frozen=True)
class Capture:
    group: str
    label: str
    source: bytes
    pixels: np.ndarray
    container: str | None
    chain: bytes | None
    tables: bytes | None
    control_sha256: str | None = None


def decoded(data, digest):
    return tifffile.imread(io.BytesIO(checked(data, digest)))


def graph_captures():
    # Two campaigns retained rasters. Other bundles have the same complete
    # TIFFs, except for EnhancedShadow=true. Match whole files before reuse.
    rgb8 = gzip.decompress((ROOT.parent / "historical_gamma_native" /
                            "gamma2.2-mode0-native.tif.gz").read_bytes())
    rgb16 = member(ROOT / "c519_threshold_v1", "native.tif.gz")
    originals = {sha256(data): data for data in (rgb8, rgb16)}
    for group in ("remove_cast", "gradation_sliders", "threshold", "metadata", "default_fields"):
        bundle = ROOT / f"c519_{group}_v1"
        session = json.loads(member(bundle, "session.json"))
        chain = member(bundle, "rgb-chain.bin.gz")
        if group in ("metadata", "default_fields"):
            verification = "verification.json" + (".gz" if group == "default_fields" else "")
            cases = json.loads(member(bundle, verification))["cells"]
            base = "m1-missing"
        else:
            cases, base = session["sources"], "missing-baseline"
        for label, case in sorted(cases.items()):
            source = source_bytes(bundle, base, label, case["source_sha256"])
            lut_name = "rgb-luts.bin.gz"
            if group == "default_fields":
                mapping = session["mapping"][label]
                lut_name = mapping["lut"]
                raster = checked(member(bundle, mapping["native"]), case["native_rgb_sha256"])
                dtype = "<u2" if case["native_output_bits"] == 16 else "u1"
                pixels = np.frombuffer(raster, dtype=dtype).reshape(SHAPE)
                digest = case["native_tiff_file_sha256"]
                if digest in originals:
                    equal(decoded(originals[digest], digest), pixels, label + " retained raster")
                elif label == "m1-enhancedshadow-true":
                    digest = None  # Original RGB16 raster only.
                else:
                    raise ValueError(f"missing native TIFF for {label}")
            elif group == "metadata":
                digest = case["native_tiff_file_sha256"]
                pixels = decoded(originals[digest], digest)
                checked(pixels.astype(pixels.dtype.newbyteorder("<")).tobytes(),
                        case["native_pixels_sha256"])
                if case["native_bits_per_sample"] != pixels.itemsize * 8:
                    raise ValueError(f"native bit depth mismatch for {label}")
                rgb8 = pixels if pixels.dtype == np.uint8 else (pixels >> 8).astype(np.uint8)
                stored = checked(member(bundle, "native-rgb8.bin.gz"), case["decoded_rgb8_sha256"])
                equal(rgb8, np.frombuffer(stored, np.uint8).reshape(SHAPE), label + " decoded RGB8")
            else:
                digest = session["captures"][label]["reference"]["native_tiff_sha256"]
                pixels = decoded(member(bundle, "native.tif.gz"), digest)
            tables = member(bundle, lut_name)
            if group in ("metadata", "default_fields"):
                checked(chain, case["rgb_chain_sha256"])
                checked(tables, case["rgb_luts_sha256"])
            pair = ISOLATED.get((group, label))
            control_hash = cases[pair[2]]["source_sha256"] if pair else None
            yield Capture(group, label, source, pixels, digest, chain, tables, control_hash)


def raw_captures():
    # Each campaign's baseline is repeated. Include each differential once.
    for group, label in (
        ("color_noise_zero_true", "zero-true"),
        ("color_temperature_zero_tint_zero", "ct0-tint0"),
        ("contrast_zero_brightness_zero", "contrast0-brightness0"),
        ("endpoints_one", "endpoints-one"),
        ("color_noise_radius2", "radius2"),
        ("ev_1p5", "ev-1p5"),
    ):
        bundle = ROOT / f"c519_{group}_v1"
        session = json.loads(member(bundle, "session.json"))
        if group == "ev_1p5":
            base, prefix = "baseline", "v2-ev1p5"
            source_hash = session["source"]["candidate_sha256"]
            digest = session["v2_accepted"]["ev1p5_native_tiff_sha256"]
            chain_hash = session["v2_accepted"]["ev1p5_chain_sha256"]
        else:
            base, prefix = "reference", label
            source_hash = session["fixture"]["candidate_sha256"]
            record = session["final_boundaries"]
            if label == "radius2":
                prefix, record = "full-state-radius2", record["radius2"]
            digest = record.get("native_tiff_sha256") or record["tiff_sha256"]
            chain_hash = record["rgb_chain_sha256"]
        source = source_bytes(bundle, base, label, source_hash)
        pixels = decoded(member(bundle, prefix + "-native.tif.gz"), digest)
        chain = checked(member(bundle, prefix + "-rgb-chain.bin.gz"), chain_hash)
        yield Capture(group, label, source, pixels, digest, chain, None)

    bundle = ROOT / "c519_noise_filter_bias_zero_v3"
    session = json.loads((bundle / "session.json").read_bytes())
    source = checked(member(bundle, "dust-true-bias-0.fff.gz"), session["source_sha256"])
    digest = session["native_tiff_sha256"]
    pixels = decoded(member(bundle, "reference-native.tif.gz"), digest)
    yield Capture("noise_filter_bias_zero", "dust-true-bias-0", source, pixels, digest, None, None)

def equal(actual, expected, stage):
    if actual.shape != expected.shape or actual.dtype != expected.dtype:
        raise ValueError(f"{stage} shape or data type mismatch")
    differences = int(np.count_nonzero(actual != expected))
    if differences:
        raise ValueError(f"{stage} differs in {differences}/{expected.size} components")


def control_geometry(capture):
    """Prove the geometry using an admitted FFF differing in just one setting."""
    key, value, _ = ISOLATED[capture.group, capture.label]
    settings = read_c519(capture.source)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    if type(correction.get(key)) is not int or correction[key] == value:
        raise ValueError(f"{capture.label} requires a different integer {key}")
    correction[key] = value
    control = checked(replace_c519(capture.source, settings), capture.control_sha256)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "control.fff"
        path.write_bytes(control)
        return render.validate_supported(read_scanner_fff(path, load_ifd0_pixels=False))


def raw_stages(fff, *, isolated=None):
    """Predict all three stages from the untouched mosaic and selected settings."""
    ic = fff.settings["ImageCorrection"]
    geometry = control_geometry(isolated) if isolated else render.validate_supported(fff)
    if geometry != (48, 32, 4, 4, 4, 4) or ic["FilmCurve"] != 2:
        raise ValueError("unexpected geometry or film curve")
    radius = ic.get("ColorNoiseRadius") or None
    demosaiced = render._render_geometry(
        fff, geometry, lambda rows: rows, np.uint16, "offline stage check",
        ic.get("EV", 1.0), ic.get("ColorTemperature"), ic.get("Tint"),
        color_noise_radius=radius,
    )
    corrected = render.correct_rgb16(demosaiced, ic["FilmCurve"])
    # The third stage in these captures copies every bit, including the
    # low two bits that are subsequently lost in the 14-bit table index.
    return np.stack((demosaiced, corrected, corrected))


def serialize(tables, codes, dtype):
    mapped = tables[np.arange(3), codes]
    if dtype == np.uint16:
        return mapped << 2
    if dtype == np.uint8:
        return (mapped >> 6).astype(np.uint8)
    raise ValueError(f"unexpected native type {dtype}")


def compare_selection(capture, path, controls):
    path.write_bytes(capture.source)
    fff = read_scanner_fff(path, load_ifd0_pixels=False)
    ic = fff.settings["ImageCorrection"]
    label = capture.label
    # Neutral fields here are an explicit hypothesis for these known missing
    # keys only. Check against all 49,152 native entries whenever available.
    effective = {**neutral(), **ic}
    tables = selected_curve_graph(effective)
    if capture.tables is not None:
        observed = np.frombuffer(capture.tables, "<u2").reshape(3, 16384)
        equal(tables, observed, label + " selected tables")
    expected = capture.pixels
    if (ic["Mode"], expected.dtype.name) not in ((0, "uint8"), (1, "uint16")):
        raise ValueError(f"{label} unexpected native mode or raster dtype")
    if expected.shape != SHAPE:
        raise ValueError(f"{label} native geometry mismatch")
    chain = (np.frombuffer(capture.chain, "<u2").reshape(3, *SHAPE)
             if capture.chain is not None else None)
    rejected = (capture.group, label) in ISOLATED
    if rejected:
        for entry in (render.render_x5_rgb14, render.render_rgb8):
            try:
                entry(fff)
            except UnsupportedFFF as error:
                if "selected C519 ImageCorrection" not in str(error):
                    raise
            else:
                raise ValueError(f"{label} unexpectedly accepted")
        if chain is None:
            raise ValueError(f"{label} lacks a native chain for the isolated setting")
    # Test the hypothesis that this one field has no pixel effect on this
    # input. The control supplies geometry only. No captured samples enter
    # demosaicing, correction, table indexing or serialization.
    stages = raw_stages(fff, isolated=capture if rejected else None)
    if chain is not None:
        equal(stages, chain, label + " three raw stages")
    codes = stages[-1] >> 2
    if not rejected:
        equal(render.render_x5_rgb14(fff), codes, label + " X5 indices")
        rgb8 = expected if expected.dtype == np.uint8 else (expected >> 8).astype(np.uint8)
        equal(render.render_rgb8(fff), rgb8, label + " public RGB8")
    equal(serialize(tables, codes, expected.dtype), expected, label + " native output")

    def challenge(name, other_tables, other_codes=codes):
        wrong = serialize(other_tables, other_codes, expected.dtype)
        changes = np.abs(wrong.astype(np.int32) - expected)
        if not changes.any():
            raise ValueError(f"{name} fails to distinguish the proposed rule")
        controls[name] = {
            "changed_table_words": int(np.count_nonzero(tables != other_tables)),
            "changed_rgb16_components": int(np.count_nonzero(changes)),
            "maximum_absolute_delta": int(changes.max()),
        }

    if capture.group == "remove_cast" and label == "s0-h0":
        for fields in (("Shadow",), ("Highlight",), ("Shadow", "Highlight")):
            changed = dict(effective)
            for field in fields:
                extreme = min if field == "Shadow" else max
                changed[field] = [extreme(ic[field][1:])] * 4
            challenge("broadcast stored " + " and ".join(fields), selected_curve_graph(changed))
        challenge("use per-channel Gray output",
                  selected_curve_graph(effective, gray_output=tuple(ic["Gray"][1:])))
    elif label == "m1-enhancedshadow-true":
        challenge("ignore EnhancedShadow", selected_curve_graph({**effective, "EnhancedShadow": False}))
    elif label in ("radius2", "ev-1p5"):
        baseline = member(ROOT / "c519_threshold_v1", "rgb-chain.bin.gz")
        unchanged = np.frombuffer(baseline, "<u2").reshape(3, *SHAPE)[-1] >> 2
        challenge("ignore " + label, tables, unchanged)
    return "source (offline only)" if rejected else "source"


def radius_ten(path):
    """A hash check only. No retained native TIFF or chain bytes for this case."""
    session = json.loads(member(ROOT / "c519_color_noise_radius_v3", "session.json"))
    base = member(ROOT / "c519_endpoints_one_v1", "reference.fff.gz")
    settings = read_c519(base)
    settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]["ColorNoiseRadius"] = 10
    source = checked(replace_c519(base, settings), session["fixture"]["sha256"])
    path.write_bytes(source)
    fff = read_scanner_fff(path)
    stages = raw_stages(fff)
    checked(stages.astype("<u2").tobytes(), session["final_boundaries"]["rgb_chain_sha256"])
    tables = selected_curve_graph({**neutral(), **fff.settings["ImageCorrection"]})
    predicted = serialize(tables, stages[-1] >> 2, np.uint8)
    # Previously recorded decoded pixel digest in test_cli.py.
    checked(predicted.tobytes(), "d75b14f5843a00d2429d69e769e0d26ef4882738a62480885aecbd976d2084e8")
    equal(render.render_rgb8(fff), predicted, "radius ten decoded RGB8")
    return {"source_sha256": sha256(source), "chain_sha256": sha256(stages.astype("<u2").tobytes()),
            "decoded_rgb8_sha256": sha256(predicted.tobytes())}


def audit():
    counts, distinct, controls = Counter(), {}, {}
    detail = {}
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "input.fff"
        for collect in (graph_captures, raw_captures):
            for capture in collect():
                method = compare_selection(capture, path, controls)
                counts[method] += 1
                counts["captured tables"] += int(capture.tables is not None)
                counts["predicted complete chains"] += int(capture.chain is not None)
                counts["native TIFF"] += int(capture.container is not None)
                counts[f"{method} RGB{capture.pixels.itemsize * 8}"] += 1
                for name, value in (("sources", capture.source), ("tables", capture.tables),
                                    ("chains", capture.chain), ("rasters", capture.pixels.tobytes())):
                    if value is not None:
                        distinct.setdefault(name, set()).add(sha256(value))
                detail.setdefault(capture.group, {}).setdefault(method, []).append(capture.label)
        hashes = radius_ten(path)
    return {
        "scope": "40x24 saved selections only. Counts include repeated baselines and deduplicated data.",
        "cases": detail, "counts": dict(counts),
        "distinct": {key: len(values) for key, values in distinct.items()},
        "negative_controls": controls,
        "separate_radius_10_hash_only": hashes,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
