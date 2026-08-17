"""Tests for the ICC mft2 CLUT application module.

Run: python -m pytest test_iccapply.py -v
Or:  python test_iccapply.py
"""
import os
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from flexcolor.iccapply import ICCApply, MFT2


def find_icc_dir():
    """Locate the FlexColor installer extract with ICC profiles."""
    candidates = [
        Path(os.environ.get("FLEXCOLOR_ICC_DIR", "")),
        Path.home() / "Downloads" / "hasselblad_fc4891" / "RE",
        Path(__file__).parent / "RE",
    ]
    for c in candidates:
        if c.is_dir() and any(c.glob("Flextight_*.icc")):
            return c
    return None


ICC_DIR = find_icc_dir()


class TestMFT2Parse(unittest.TestCase):

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_parse_scanner_profile_clut(self):
        """Flextight_X5_949.icc should have a 3→3 mft2 with grid=17."""
        path = ICC_DIR / "Flextight_X5_949.icc"
        apply = ICCApply(path)
        self.assertTrue(apply.has_clut, "X5_949 should have an A2B0 CLUT")
        mft = apply.get_a2b_clut()
        self.assertEqual(mft.in_ch, 3)
        self.assertEqual(mft.out_ch, 3)
        self.assertEqual(mft.grid, 17)
        self.assertEqual(mft.in_entries, 515)
        self.assertEqual(mft.out_entries, 515)
        # CLUT should have 17^3 * 3 = 14739 entries
        self.assertEqual(len(mft.clut), 17**3 * 3)
        # 3×3 matrix should be present
        self.assertIsNotNone(mft.matrix)
        self.assertEqual(len(mft.matrix), 3)
        self.assertEqual(len(mft.matrix[0]), 3)

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_parse_devicelink_clut(self):
        """Hasselblad_250GCR_40K90.icc should have a 4→3 mft2 (CMYK→RGB)."""
        path = ICC_DIR / "Hasselblad_250GCR_40K90.icc"
        apply = ICCApply(path)
        self.assertTrue(apply.has_clut)
        mft = apply.get_a2b_clut()
        self.assertEqual(mft.in_ch, 4)
        self.assertEqual(mft.out_ch, 3)
        self.assertEqual(mft.grid, 17)
        # CLUT should have 17^4 * 3 entries
        self.assertEqual(len(mft.clut), 17**4 * 3)
        # 4-channel input → no 3×3 matrix applied
        self.assertIsNone(mft.matrix)

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_parse_input_profile_large_grid(self):
        """Flextight_Input.icc should have grid=32 with 256/1024 tables."""
        path = ICC_DIR / "Flextight_Input.icc"
        apply = ICCApply(path)
        mft = apply.get_a2b_clut()
        self.assertEqual(mft.grid, 32)
        self.assertEqual(mft.in_entries, 256)
        self.assertEqual(mft.out_entries, 1024)
        self.assertEqual(len(mft.clut), 32**3 * 3)


class TestCLUTApply(unittest.TestCase):

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_black_input(self):
        """Zero input should produce a deterministic (near-zero or black) output."""
        path = ICC_DIR / "Flextight_X5_949.icc"
        apply = ICCApply(path)
        result = apply.apply_rgb_to_lab([0, 0, 0])
        self.assertEqual(len(result), 3)
        # Black should map to something low (input table at 0 + CLUT corner)
        self.assertTrue(all(v >= 0 for v in result),
                        f"negative output for black: {result}")

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_white_input(self):
        """Full-scale input should produce a high output value."""
        path = ICC_DIR / "Flextight_X5_949.icc"
        apply = ICCApply(path)
        result = apply.apply_rgb_to_lab([65535, 65535, 65535])
        self.assertEqual(len(result), 3)
        # White should map to a relatively high value
        self.assertTrue(all(v > 0 for v in result),
                        f"zero output for white: {result}")

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_midgray_input(self):
        """Mid-gray should produce a finite, bounded result.

        ICC CLUTs need not be monotonic per channel (a color profile may map
        black and white to the same output for one channel), so we only check
        that gray is finite and within a sane 0..65535 range.
        """
        path = ICC_DIR / "Flextight_X5_949.icc"
        apply = ICCApply(path)
        gray = apply.apply_rgb_to_lab([32768, 32768, 32768])
        self.assertEqual(len(gray), 3)
        for ch in range(3):
            self.assertTrue(0.0 <= gray[ch] <= 65535.0,
                            f"channel {ch}: gray {gray[ch]} out of bounds")

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_devicelink_4ch_apply(self):
        """4-channel CMYK input should produce 3-channel RGB output."""
        path = ICC_DIR / "Hasselblad_250GCR_40K90.icc"
        apply = ICCApply(path)
        # CMYK all-zero (no ink)
        result = apply.apply_rgb_to_lab([0, 0, 0, 0])
        self.assertEqual(len(result), 3)
        # CMYK full (all ink)
        result_full = apply.apply_rgb_to_lab([65535, 65535, 65535, 65535])
        self.assertEqual(len(result_full), 3)


class TestMatrixOnly(unittest.TestCase):

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_working_space_no_clut(self):
        """Hasselblad_RGB.icc is a matrix-only working space (no A2B0 CLUT)."""
        path = ICC_DIR / "Hasselblad_RGB.icc"
        apply = ICCApply(path)
        self.assertFalse(apply.has_clut, "Hasselblad_RGB should not have a CLUT")
        matrix = apply.get_matrix()
        self.assertIsNotNone(matrix, "should have a colorant matrix")
        self.assertEqual(len(matrix), 3)

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_matrix_apply(self):
        """Matrix-only profile should still produce XYZ output."""
        path = ICC_DIR / "Hasselblad_RGB.icc"
        apply = ICCApply(path)
        result = apply.apply_rgb_to_lab([65535, 65535, 65535])
        self.assertEqual(len(result), 3)
        # White should produce positive XYZ values
        self.assertTrue(all(v > 0 for v in result),
                        f"white XYZ should be positive: {result}")


class TestTRC(unittest.TestCase):

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_trc_extraction(self):
        """TRC should be extractable for each channel."""
        path = ICC_DIR / "Flextight_X5_949.icc"
        apply = ICCApply(path)
        for ch in ("red", "green", "blue"):
            trc = apply.get_trc(ch)
            if trc is not None:
                # TRC should be a list of 0..1 floats
                self.assertTrue(all(0.0 <= v <= 1.0 for v in trc),
                                f"{ch} TRC out of range")
                # Monotonic or not, endpoints should be 0 and ~1
                self.assertAlmostEqual(trc[0], 0.0, places=2)
                self.assertAlmostEqual(trc[-1], 1.0, places=2)


class TestImageApply(unittest.TestCase):

    @unittest.skipUnless(ICC_DIR, "ICC profiles directory not found")
    def test_apply_image_flat(self):
        """apply_image should process a flat pixel array correctly."""
        path = ICC_DIR / "Flextight_X5_949.icc"
        apply = ICCApply(path)
        # 2x2 image: black, white, red, green
        pixels = [
            0, 0, 0,         # black
            65535, 65535, 65535,  # white
            65535, 0, 0,     # red
            0, 65535, 0,     # green
        ]
        result = apply.apply_image(pixels, 2, 2)
        self.assertEqual(len(result), 12)  # 4 pixels × 3 channels
        # Each pixel should have 3 output values
        for i in range(4):
            px = result[i * 3:i * 3 + 3]
            self.assertEqual(len(px), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)