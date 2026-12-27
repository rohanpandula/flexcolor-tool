"""Rebuild additional historical C519 differentials, with no native execution.

Every source digest comes from C519_SETTINGS_BOUNDARY.md. Pixel hashes are
the older, independent test_cli.py references. These cases complement the
stored source deltas in verify_selected_pipeline. No source or TIFF is saved.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile

import numpy as np

from flexcolor import scanner_render as render
from flexcolor.inversion import apply_c519_post_lut_color_controls
from flexcolor.scanner_direct import _apply_usm_rgb14_rows
from flexcolor.scanner_fff import read_scanner_fff
from research.build_c519_variants import c519_allocation, read_c519, replace_c519, sha256
from research.direct_color_recovery import selected_curve_graph
from research.direct_graph_audit import neutral
from research.verify_selected_pipeline import ROOT, SHAPE, checked, decoded, equal, member


def recover(base, record):
    """Recreate the recorded XML byte order and fixed-width Boolean spelling."""
    changes = record["changes"]
    document = read_c519(base)
    chosen = document["ImageSettings"][document["CurrentIx"]]["ImageCorrection"]
    chosen.update(changes)
    wide = next((key for key in ("ApplyUSM", "ApplyDust") if changes.get(key) is True), None)
    if wide:
        # The original Boolean pairs have the same XML length. Leave other
        # true values, such as EmbedProfile, in their normal compact form.
        chosen[wide] = False
        data = replace_c519(base, document)
        offset, size = c519_allocation(data)
        start = data.index(b"<key>" + wide.encode("ascii") + b"</key>", offset, offset + size)
        pos = data.index(b"<false/>", start, offset + size)
        data = data[:pos] + b"<true />" + data[pos + 8:]
        chosen[wide] = True
    else:
        data = replace_c519(base, document)
    if read_c519(data) != document:
        raise ValueError(f"selected record drifted in {record['name']}")
    return checked(data, record["source_sha256"])


def selected_output(fff):
    """Compose the isolated, already validated effects using selected fields."""
    indices = render.render_x5_rgb14(fff)
    correction = fff.settings["ImageCorrection"]
    fields = {**neutral(), **correction}
    # These isolated controls act after the neutral curve graph. The captured
    # EndPoints=[25,25] does not provide the output endpoints. DotColor does.
    contrast = fields.pop("Contrast", 0)
    brightness = fields.pop("Brightness", 0)
    if fields.get("EndPoints") == [25, 25]:
        del fields["EndPoints"]
    tables = selected_curve_graph(fields)
    mapped = tables[np.arange(3), indices]
    if contrast or brightness:
        mapped = render._isolated_slider_lut(contrast, brightness)[mapped]
    encoded = apply_c519_post_lut_color_controls(
        mapped,
        color_corr=fields.get("ColorCorr") if fields.get("ApplyCC", True) else None,
        saturation=fields.get("Saturation", 0),
        lightness=fields.get("Lightness", 0),
    )
    if fields.get("ApplyUSM", True) and fields.get("USMAmount", 0):
        encoded = _apply_usm_rgb14_rows(
            encoded, halo_start=0, output_start=0, output_rows=SHAPE[0], image_height=SHAPE[0],
            amount=fields["USMAmount"], noise_limit=fields["USMNoiseLimit"],
        )
    return encoded


def audit():
    ledger = json.loads(Path(__file__).with_name("c519_recovered_sources.json").read_bytes())
    base = checked(member(ROOT / "c519_endpoints_one_v1", "reference.fff.gz"), ledger["baseline_sha256"])
    offset, size = c519_allocation(base)
    original = member(ROOT / "c519_threshold_v1", "native.tif.gz")
    full, hashes, sources, rasters = [], [], set(), set()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.fff"
        for record in ledger["cases"]:
            label = record["name"]
            raw = recover(base, record)
            checked(raw[:offset] + raw[offset + size:], ledger["outside_c519_sha256"])
            path.write_bytes(raw)
            fff = read_scanner_fff(path, load_ifd0_pixels=False)
            encoded = selected_output(fff)
            rgb8 = (encoded >> 6).astype(np.uint8)
            checked(rgb8.tobytes(), record["decoded_rgb8_sha256"])
            equal(render.render_rgb8(fff), rgb8, label + " public RGB8")
            if "native_tiff_sha256" in record:
                native = decoded(original, record["native_tiff_sha256"])
                equal(encoded << 2, native, label + " native RGB16")
                full.append(label)
            else:
                hashes.append(label)
            sources.add(sha256(raw))
            rasters.add(sha256(rgb8.tobytes()))
    return {"distinct_source_files": len(sources), "distinct_rgb8_outputs": len(rasters),
            "same_retained_rgb16_tiff": full, "decoded_rgb8_hash_only": hashes}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
