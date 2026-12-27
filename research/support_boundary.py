"""Emit the current candidate matrix; runtime validators decide exact admission.

Run: python3 -m research.support_boundary
The size, curve, and settings lists are NOT a Cartesian product.
"""

import json

from flexcolor import scanner_direct as direct, scanner_mosaic_stream, scanner_render


def support_boundary():
    cells = []
    for family, mapping in (
        ("modern_histogram", direct._DIRECT_CELLS),
        ("modern_plain_gamma20", direct._DIRECT_PLAIN_GAMMA20_CELLS),
    ):
        for (width, height, ppi, holder, fingerprint), usm in sorted(mapping.items()):
            cells.append({"family": family, "size": [width, height], "ppi": ppi,
                          "holder": holder, "correction_sha256": fingerprint, "usm": usm})
    for name in (
        "_LEGACY_NEGATIVE_DIRECT_CELL", "_POSITIVE_DIRECT_CELL",
        "_POSITIVE_DIRECT_LINEAR_MASTER_CELL", "_BW_DIRECT_CELL",
        "_BW_DIRECT_USM_CELL", "_BW_SHADOW0_DIRECT_USM_CELL",
        "_BW_SHADOW0_GRAY127_DIRECT_USM_CELL", "_BW_SHADOW0_GRAY2_127_DIRECT_USM_CELL",
        "_BW_SHADOW0_HIGHLIGHT15104_DIRECT_USM_CELL", "_BW_MIXED_ANCHORS_DIRECT_USM_CELL",
    ):
        width, height, ppi, holder, fingerprint = getattr(direct, name)
        cells.append({"family": name.removeprefix("_").lower(), "size": [width, height],
                      "ppi": ppi, "holder": holder, "correction_sha256": fingerprint})
    return {
        "schema_version": 1,
        "complete_reverse_engineering": False,
        "lists_are_not_cartesian_products": True,
        "acceptance": "zero differing decoded RGB8 components, subject to all runtime guards",
        "current_ix": "nonnegative integer, omitted selects record zero, subject to cell guards",
        "ifd0_orientation": "absent or a single SHORT with value 1",
        "mosaic": {
            "geometry_candidates": sorted(scanner_render.PROVEN_ACTIVE_SIZES),
            "streaming_candidates": sorted(scanner_mosaic_stream.PROVEN_STREAMING_SIZES),
            "curve_gamma_candidates": sorted(scanner_render._SUPPORTED_CURVE_GAMMA),
            "selected_image_description": "absent",
            "raw_calibration": "synthetic DNG/camera missing-Leica-calibration fallback",
            "color_matrix1": "exact 72-byte identity C621 SRATIONAL payload only",
            "color_matrix1_sha256": "ad111f2e803e40a278c26c28579830651d388dcc088beea9d2af25279ccef1f7",
            "validator": "flexcolor.scanner_render.validate_supported",
            "additional_pixel_guards": ["native noise branch convergence", "all-uint16 scratch invariance"],
            "historical_short_container_only_curves": [1, 3],
            "historical_short_container_only_geometries": [[250, 130], [482, 26]],
            "historical_short_plain_cells_width_height_curve_gamma_mode": [
                [40, 24, 1, 2.2, 1], [40, 24, 3, 2.2, 1],
                [40, 24, 2, 1.8, 1], [40, 24, 2, 2.4, 1],
                [40, 24, 2, 2.2, 0],
                [250, 130, 2, 2.2, 1], [482, 26, 2, 2.2, 1],
            ],
            "rejected_raw_metadata": ["C628", "8769", "927C", "014A"],
        },
        "direct_rgb": {
            "configuration_count": len(cells),
            "legacy_selected_history_indices": {
                "negative": 3, "positive": 12, "positive_linear_master": 9,
                "bw": 20, "bw_usm": 18, "bw_controlled_anchors": 17,
            },
            "validator": "flexcolor.scanner_direct._validated_direct_cell",
            "additional_guards": "TIFF layout, acquisition identity, low-bit policy, legacy history/description/envelope",
            "cells": cells,
        },
        "rejected_gamma_zero": "native unchecked lookup reads beyond its child table",
        "remaining_work": "research/REVERSE_ENGINEERING_STATUS.md",
    }


if __name__ == "__main__":
    print(json.dumps(support_boundary(), indent=2))
