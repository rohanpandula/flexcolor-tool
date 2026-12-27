"""Compare static Auto Levels regions in two archived FlexColor images.

Both files are read as data. The shared hashes establish byte equality only.
They cannot identify the active device, crop or settings for a given scan.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pefile


INSTALLER_SHA256 = "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4"
PREHOOK_SHA256 = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"

# Virtual addresses in the original images. Ends are exclusive.
REGIONS = (
    ("crop_dispatch_and_endpoint_adjustment", 0x702DBE30, 0x702DC156),
    ("spatial_channel_extrema", 0x702DA910, 0x702DADAE),
    ("horizontal_three_sample_mean", 0x702DADB0, 0x702DADEE),
    ("vertical_three_sample_mean_and_extrema", 0x702DADF0, 0x702DAE5E),
    ("rgb_to_planes", 0x7025B560, 0x7025B5B2),
    ("color_manager_plane_slot", 0x70719150, 0x70719154),
    ("icm_color_manager_plane_slot", 0x707278D8, 0x707278DC),
    ("negative_channel_curve_assignment", 0x702D5B76, 0x702D5BD1),
    ("negative_curve_builder_slot", 0x7071976C, 0x70719770),
    ("negative_curve_builder_dispatch", 0x70266300, 0x7026630C),
    ("negative_curve_builder", 0x702664E0, 0x70266697),
    ("rgb14_maximum", 0x70733988, 0x70733990),
    ("enhanced_shadow_normalization", 0x70735130, 0x70735138),
    ("histogram_crop_and_accumulation", 0x702DB740, 0x702DBCCF),
    ("histogram_row_preparation", 0x702DCD90, 0x702DCEA5),
    ("histogram_channel_endpoints", 0x702DCBE0, 0x702DCC50),
    ("histogram_tail_rank", 0x702AF300, 0x702AF3E1),
    ("percent_denominator", 0x70733750, 0x70733758),
    ("default_tail_fraction", 0x70733F90, 0x70733F94),
    ("scanner_construction", 0x704432F6, 0x7044332E),
    ("device_selection", 0x700FB585, 0x700FB651),
    ("capture_scanner_selection", 0x702483C2, 0x702483DA),
    ("capture_auto_call", 0x70248CE9, 0x70248D74),
    ("ui_auto_call_1", 0x7002575B, 0x70025783),
    ("ui_auto_call_2", 0x700FA6DB, 0x700FA70A),
    ("ui_auto_call_3", 0x7016F2F7, 0x7016F316),
    ("ui_histogram_selection", 0x7016E7BC, 0x7016E815),
    ("detector_bin_step_and_filter_default", 0x702767B5, 0x702767D8),
    ("detector_range_selection", 0x70276AE7, 0x70276B2B),
    ("detector_area", 0x70276D01, 0x70276D21),
    ("detector_row_preparation", 0x70276DD0, 0x70276E4B),
    ("detector_median_of_five", 0x70278BF0, 0x70278CAA),
    ("detector_horizontal_filter", 0x70278CB0, 0x70278E2A),
    ("detector_rgb_accumulation", 0x70276E50, 0x70276EA1),
    ("detector_histogram_setup", 0x70277047, 0x70277190),
    ("detector_histogram_bins", 0x70384000, 0x7038408C),
    ("detector_histogram_add", 0x70384090, 0x70384129),
    ("detector_histogram_finish", 0x70384190, 0x70384236),
    ("detector_valid_percent", 0x70384260, 0x703842AD),
    ("detector_rank", 0x703842B0, 0x70384361),
    ("detector_permille_denominator", 0x70733920, 0x70733928),
    ("detector_percentile_pair", 0x70277351, 0x7027739B),
    ("detector_reference_vectors", 0x706E23AC, 0x706E23B8),
    ("detector_vector_angle", 0x70277C80, 0x70277D5E),
    ("detector_vector_length_sqrt", 0x7027C660, 0x7027C67D),
    ("detector_right_angle_degrees", 0x70733798, 0x707337A0),
    ("detector_film_vote", 0x70277900, 0x70277A0F),
    ("detector_eligibility", 0x70277B52, 0x70277BB2),
    ("detector_minimum_valid_percent", 0x707342A8, 0x707342B0),
    ("detector_type_read", 0x70277D70, 0x70277D7E),
    ("detector_rgb_triplets", 0x70277D80, 0x70277DF0),
    ("capture_detector_setup", 0x7035D305, 0x7035D3A3),
    ("capture_detected_type_and_triplets", 0x7035D4C7, 0x7035D528),
    ("capture_record_defaults", 0x70346E70, 0x70346EB7),
    ("capture_first_record", 0x70249C9C, 0x70249CBC),
    ("capture_selected_record", 0x70249E22, 0x70249E4D),
    ("capture_film_type_preference", 0x7024AF7D, 0x7024AFB9),
    ("capture_film_type_table", 0x7024B29C, 0x7024B2AC),
    ("capture_apply_detected_endpoints", 0x7024B092, 0x7024B0D0),
    ("capture_positive_exponent", 0x707334E8, 0x707334F0),
    ("capture_negative_exponent", 0x707338F0, 0x707338F8),
    ("histogram_initialization", 0x702D6700, 0x702D6717),
    ("histogram_reset", 0x702D6A80, 0x702D6B19),
    ("ui_histogram_auto_finish", 0x7016F316, 0x7016F353),
    ("ui_histogram_reset", 0x7016F360, 0x7016F375),
    ("ui_endpoint_sync", 0x7016E860, 0x7016EB7E),
    ("picker_dispatch_slot", 0x706E729C, 0x706E72A0),
    ("picker_route", 0x70024A40, 0x70024AD2),
    ("picker_camera_ratios", 0x70024AD2, 0x70024B52),
    ("picker_scanner_rgb", 0x70024B52, 0x70024BD2),
    ("picker_scanner_assignment", 0x70024BE0, 0x70024DDE),
    ("picker_camera_dispatch", 0x700E2320, 0x700E2387),
    ("picker_camera_parameters", 0x700E2030, 0x700E2072),
    ("white_balance_conversion", 0x705970C0, 0x7059730F),
    ("white_balance_table_90_to_600", 0x706E2530, 0x706E27F0),
    ("gray_constructor", 0x702D4840, 0x702D4A17),
    ("gray_denominator", 0x70988690, 0x70988698),
    ("gray_fixed_scale", 0x70733550, 0x70733558),
    ("gray_setting_load", 0x702D7CF0, 0x702D7D02),
    ("gray_key_binding", 0x7069F8B0, 0x7069F8C0),
    ("film_type_setting_load", 0x702D810E, 0x702D8122),
    ("film_type_key_binding", 0x7069FAF0, 0x7069FB00),
    ("auto_control_key_bindings", 0x7069F990, 0x7069FA00),
    ("auto_control_load", 0x702D7A5F, 0x702D7AAF),
    ("integer_conversion", 0x7061C3C0, 0x7061C3DC),
    ("capture_endpoint_conversion", 0x702D8700, 0x702D8793),
    ("capture_triplet_adjustment", 0x702D87A0, 0x702D8946),
)


def _hash_regions(path, expected, role):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"unexpected {role} image SHA-256")
    regions = {}
    with pefile.PE(data=data, fast_load=True) as pe:
        for name, start, end in REGIONS:
            block = pe.get_data(start - pe.OPTIONAL_HEADER.ImageBase, end - start)
            if len(block) != end - start:
                raise ValueError(f"incomplete {role} region {name}")
            regions[name] = {
                "start": hex(start),
                "end_exclusive": hex(end),
                "sha256": hashlib.sha256(block).hexdigest(),
            }
    return regions


def compare(installer, prehook):
    original = _hash_regions(installer, INSTALLER_SHA256, "installer")
    archived = _hash_regions(prehook, PREHOOK_SHA256, "prehook")
    for name, region in original.items():
        if region != archived[name]:
            raise ValueError(f"region differs between images for {name}")
    return {
        "installer_sha256": INSTALLER_SHA256,
        "prehook_sha256": PREHOOK_SHA256,
        "matching_regions": len(original),
        "regions": original,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", required=True, type=Path)
    parser.add_argument("--prehook", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.installer, args.prehook), indent=2))
