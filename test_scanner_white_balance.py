"""Native C519 identity-profile inputs recorded in C519_SETTINGS_BOUNDARY.md."""

import hashlib
import struct

import numpy as np
import pytest

from flexcolor import scanner_render, scanner_white_balance as balance


def test_temperature_knots_match_installer_numeric_data():
    # Ordered subset of the 31 records at file offset 0x6e0e10, checked in
    # the original installer and the separate historical reference copy.
    data = b"".join(struct.pack("<4d", key, *row) for key, row in sorted(balance._KNOTS.items()))
    assert hashlib.sha256(data).hexdigest() == "c7a7e3ce073bd30645407bd40b6720d8f96bc541f3be657d586efa3bf43372f9"


@pytest.mark.parametrize("kelvin,expected", [
    (2000, (1.0, 1.2743336953797308, 8.778417266187027)),
    (3200, (1.0, 1.0595246726505518, 2.3701060689610416)),
    (4000, (1.0, 1.0097939531684559, 1.5669273068980734)),
])
def test_native_binary64_gains(kelvin, expected):
    assert balance._gains(kelvin, None) == expected


@pytest.mark.parametrize("temperature,tint,expected", [
    (2000, None, (4096, 5219, 35956)),
    (3200, None, (4096, 4339, 9707)),
    (3200, 0.0, (4096, 4339, 9707)),
    (3200, 0.01, (4096, 4532, 7691)),
    (3200, -0.01, (4096, 4157, 13318)),
    (4000, None, (4096, 4136, 6418)),
    (6500, None, (4741, 4594, 4096)),
    (10000, None, (6292, 6125, 4096)),
])
def test_complete_uint16_range_at_every_bayer_phase(temperature, tint, expected):
    assert balance.multipliers(temperature, tint) == expected
    domain = np.arange(65536, dtype=np.uint16).reshape(256, 256)
    source = np.repeat(np.repeat(domain, 2, axis=0), 2, axis=1)
    actual = scanner_render._apply_c519_color_temperature(source, temperature, tint)
    red, green, blue = expected
    for i, gain in enumerate((red, green, green, blue)):
        reference = np.clip(domain.astype(np.uint64) * gain // 4096, 1, 65535)
        np.testing.assert_array_equal(actual[i // 2::2, i % 2::2], reference)


def test_generated_gain_disagreement_never_uses_captured_integers(monkeypatch):
    monkeypatch.setattr(balance, "_gains", lambda *args: (1.0, 1.0, 1.0))
    with pytest.raises(ValueError, match="differ from native reference"):
        balance.multipliers(3200, 0.01)


def test_white_balance_gate_is_strict_about_plist_types():
    for pair in ((3200, -0.0), (0, -0.0), (False, 0.0), (3200, 0), (3200.0, None),
                 ([], None), (None, []), (3200, {}), (None, True), (4892, None)):
        assert not balance.supported(*pair)
        with pytest.raises(ValueError, match="unsupported"):
            balance.multipliers(*pair)


def test_inactive_white_balance_preserves_the_input():
    source = np.full((2, 2), 4095, dtype=np.uint16)
    assert scanner_render._apply_c519_color_temperature(source, None) is source
    assert scanner_render._apply_c519_color_temperature(source, None, 0.01) is source
    assert scanner_render._apply_c519_color_temperature(source, 0, 0.0) is source
    np.testing.assert_array_equal(source, np.full((2, 2), 4095, dtype=np.uint16))


def test_renderer_rejects_unsupported_temperature_and_tint():
    source = np.full((2, 2), 4095, dtype=np.uint16)
    for unsupported_temperature, unsupported_tint in (
        (True, None), (3200.0, None), (0, None), (0, -0.0), (3199, None),
        (6501, None),
        (None, 0.0), (None, -0.01), (None, 0.02), (None, True),
        (3200, -0.0), (3200, 0.02), (3200, 0), (3200, True),
        (3200, float("nan")), (3200, float("inf")),
        (2000, 0.0), (4000, 0.01), (6500, -0.01), (10000, 0.0),
    ):
        with pytest.raises(ValueError, match="unsupported"):
            scanner_render._apply_c519_color_temperature(
                source, unsupported_temperature, unsupported_tint,
            )
