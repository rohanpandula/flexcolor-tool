"""Check the OSRAM generic lamp graph separately from the A4 data sheet."""
import os
from pathlib import Path

import numpy as np
import pytest

from research import linex_family


def test_centered_band_integration_with_steps_and_zero_extension():
    wave = np.array([400., 410., 410., 420.])
    power = np.array([1., 1., 0., 2.])
    centers = np.arange(390., 431., 10.)
    # Two halves of a rectangular step, followed by a rising triangle.
    np.testing.assert_allclose(linex_family._average(wave, power, centers),
                               [0., .5, .75, .75, 0.])


def test_family_rejects_wrong_sheet_and_invalid_grids(tmp_path):
    pdf = tmp_path / "wrong.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(ValueError, match="OSRAM 123"):
        linex_family.spectrum(pdf, [400, 410])
    for grid in ([], [450], [540, 540], [410, 400], [450, np.nan], [410, 420, 431]):
        with pytest.raises(ValueError, match="wavelengths"):
            linex_family.spectrum(pdf, grid)


def test_archived_family_plot():
    if not os.environ.get("OSRAM_LINEX_FAMILY"):
        pytest.skip("requires the OSRAM 123 D05 E brochure")
    pdf = Path(os.environ["OSRAM_LINEX_FAMILY"])
    for step in (1, 10):
        power = linex_family.spectrum(pdf, np.arange(350, 851, step))
        assert power[0] == power[-1] == 0
        assert power.min() >= 0
        assert power.sum()*step == pytest.approx(41.41515, abs=.005)
    y = linex_family.spectrum(pdf, np.arange(400, 711, 10))
    np.testing.assert_allclose(y[[14, 15, 19, 23]], [.52616, .44904, .36754, .22451], atol=.001)
    assert y.sum() == pytest.approx(4.02037, abs=.001)
