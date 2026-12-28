import hashlib
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from flexcolor.scanner_color_noise import (
    LOGICAL_HEIGHT,
    LOGICAL_WIDTH,
    OWNER_X,
    OWNER_Y,
    PREFILTER_KERNEL_SHA256,
    RADIUS2_KERNEL_SHA256,
    RADIUS10_KERNEL_SHA256,
    apply_color_noise,
    apply_color_noise_radius10,
    replay_h1_radius10,
    replay_h2_radius10,
)


_SHAPE = (512, 512)
_CAPTURE_ROWS = 88
_DIRECTION_FIELD = 0x70
_FLOAT_FIELDS = (0xF8, 0x100, 0x104, 0x108, 0x10C, 0x11C, 0x120)
_FIELDS = (_DIRECTION_FIELD, *_FLOAT_FIELDS)
_EVIDENCE = (
    Path(__file__).resolve().parent
    / "research"
    / "evidence"
    / "c519_color_noise_radius_v3"
)
_RADIUS2_EVIDENCE = (
    Path(__file__).resolve().parent
    / "research"
    / "evidence"
    / "c519_color_noise_radius2_v1"
)
_SYNTHETIC_HASHES = {
    2: {
        0x100: "6fe55df231e3095962cbf782bf3902ee45b62b8973b4660183bea9ee4a7b2afe",
        0x104: "468964aa30b81cd5d3e7021587239ce352c0f52fa4bb206d04a11c312379df51",
        0x108: "c53fe7c8c212bf725f2436fe31cf9916eb15fe62bb49785fe8ca66fa0ad3a58c",
        0x10C: "c3ba0bb1c49003e650877d1fd52403d8617c2f13bffb80b47d0810c8efbebbbf",
        0x11C: "d7c34745af7428ae3e4d2462e89710712fdc86cd34f89afac1f35e800cbd5587",
        0x120: "cc08ff461d59ce8ceaa27a4b9192f0255e3d1d5380e00ffa872151966620fd23",
    },
    10: {
        0x100: "0bfc6e5ba78730ab70b7aa786f2d350baac57c6a76f2271846ff338cdab80a00",
        0x104: "2bebef1974900b9c69b14559c58875a8c385f91fe66e9431239e87d0a6580a29",
        0x108: "6b4867192eba1e18459c6335ad8dcbbb2455155ee92671f205202dc013bb50f8",
        0x10C: "d6540ad4dc798556c1491aeb7644c3a9d61f92e02191a9c6eb02957f0a0042fa",
        0x11C: "d7c34745af7428ae3e4d2462e89710712fdc86cd34f89afac1f35e800cbd5587",
        0x120: "cc08ff461d59ce8ceaa27a4b9192f0255e3d1d5380e00ffa872151966620fd23",
    },
}


def _empty_planes():
    return {
        _DIRECTION_FIELD: np.zeros(_SHAPE, dtype="<u2"),
        **{field: np.zeros(_SHAPE, dtype="<f4") for field in _FLOAT_FIELDS},
    }


def _expand_snapshot(snapshot):
    planes = _empty_planes()
    for field, block in snapshot["blocks"].items():
        dtype = "<u2" if field == _DIRECTION_FIELD else "<f4"
        planes[field][:_CAPTURE_ROWS] = np.frombuffer(block, dtype=dtype).reshape(
            _CAPTURE_ROWS,
            512,
        )
    return planes


def _assert_captured_state(planes, snapshot):
    for field in _FIELDS:
        assert planes[field][:_CAPTURE_ROWS].tobytes() == snapshot["blocks"][field]


@pytest.fixture(scope="module")
def native_capture():
    path = _EVIDENCE / "verify.py"
    spec = importlib.util.spec_from_file_location("_c519_color_noise_evidence", path)
    assert spec is not None and spec.loader is not None
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    return verifier.load_capture()


@pytest.fixture(scope="module")
def native_radius2_capture():
    path = _RADIUS2_EVIDENCE / "verify.py"
    spec = importlib.util.spec_from_file_location("_c519_color_noise_radius2_evidence", path)
    assert spec is not None and spec.loader is not None
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    return verifier.load_capture()


def test_captured_geometry_and_kernel_hashes_are_pinned():
    assert (LOGICAL_WIDTH, LOGICAL_HEIGHT) == (102, 86)
    assert (OWNER_X, OWNER_Y) == (slice(32, 72), slice(32, 56))
    assert RADIUS2_KERNEL_SHA256 == (
        "a5378d24d39d30febb5f676699be4dd6ddadd053d48f8eddcd8a1f3ec7563388"
    )
    assert RADIUS10_KERNEL_SHA256 == (
        "2de46fb8d93ab5adeee3c4c97d7ffe3f242400dcc8b0187a0654132b65bf2a1b"
    )
    assert PREFILTER_KERNEL_SHA256 == (
        "ae6f89c34b78da05b661e0c4757dc4e790e76352491adff28c24d800d27fdf9e"
    )


def test_h1_matches_native_full_captured_state(native_capture):
    snapshots = native_capture["snapshots"]
    planes = _expand_snapshot(snapshots["h1_pre"])

    replay_h1_radius10(
        planes[0x70],
        planes[0xF8],
        planes[0x100],
        planes[0x104],
        planes[0x11C],
        planes[0x120],
    )

    _assert_captured_state(planes, snapshots["h1_mid"])


def test_h2_matches_native_full_captured_state(native_capture):
    snapshots = native_capture["snapshots"]
    planes = _expand_snapshot(snapshots["h1_mid"])

    result = replay_h2_radius10(
        planes[0x100],
        planes[0x104],
        planes[0x108],
        planes[0x10C],
        planes[0x11C],
        planes[0x120],
    )

    assert result[0] is planes[0x100]
    assert result[1] is planes[0x104]
    _assert_captured_state(planes, snapshots["h2_post"])


@pytest.mark.slow
def test_chained_replay_matches_native_full_captured_state(native_capture):
    snapshots = native_capture["snapshots"]
    planes = _expand_snapshot(snapshots["h1_pre"])

    result = apply_color_noise_radius10(
        planes[0x70],
        planes[0xF8],
        planes[0x100],
        planes[0x104],
        planes[0x108],
        planes[0x10C],
        planes[0x11C],
        planes[0x120],
    )

    assert result[0] is planes[0x100]
    assert result[1] is planes[0x104]
    _assert_captured_state(planes, snapshots["h2_post"])


@pytest.mark.slow
def test_radius2_chained_replay_matches_native_full_captured_state(
    native_radius2_capture,
):
    snapshots = native_radius2_capture["snapshots"]
    planes = _expand_snapshot(snapshots["h1_pre"])

    result = apply_color_noise(
        planes[0x70],
        planes[0xF8],
        planes[0x100],
        planes[0x104],
        planes[0x108],
        planes[0x10C],
        planes[0x11C],
        planes[0x120],
        radius=2,
    )

    assert result[0] is planes[0x100]
    assert result[1] is planes[0x104]
    _assert_captured_state(planes, snapshots["h2_post"])


def test_h1_opposite_diagonal_special_case_and_count_semantics():
    planes = _empty_planes()
    planes[0x100][30, 30] = np.float32(0.75)
    planes[0x70][30, 30] = 0x0250
    planes[0x11C][30, 30] = np.float32(4.0)

    # Same NE direction and high-byte count, without the exact full-word
    # opposite-diagonal special case.
    planes[0x100][36, 50] = np.float32(0.75)
    planes[0x70][36, 50] = 0x0210
    planes[0x11C][36, 50] = np.float32(4.0)

    replay_h1_radius10(
        planes[0x70],
        planes[0xF8],
        planes[0x100],
        planes[0x104],
        planes[0x11C],
        planes[0x120],
    )

    assert planes[0x11C][30, 30].view("<u4") == 0x40400000
    assert planes[0x11C][36, 50].view("<u4") == 0


@pytest.mark.slow
@pytest.mark.parametrize("radius", (2, 10))
def test_deterministic_synthetic_chain_hashes(radius):
    planes = _empty_planes()
    planes[0x108].fill(np.float32(-123.25))
    planes[0x10C].fill(np.float32(456.5))
    planes[0x11C].fill(np.float32(17.0))
    nan_sentinel = np.array([0x7FC12345], dtype="<u4").view("<f4")[0]
    planes[0x120].fill(nan_sentinel)

    y, x = np.indices((_CAPTURE_ROWS, 104), dtype=np.uint32)
    mask = ((x * 37 + y * 101 + x * y * 13) ^ ((x + 7) * (y + 11) * 3)) & 255
    popcount = np.array([value.bit_count() for value in range(256)], dtype=np.uint16)
    planes[0x70][:_CAPTURE_ROWS, :104] = mask.astype(np.uint16) | (
        popcount[mask].astype(np.uint16) << 8
    )
    planes[0xF8][:_CAPTURE_ROWS, :104] = (
        (x * 40503 + y * 27611 + x * y * 7919 + 4000) & 65535
    ).astype(np.float32)
    c0 = ((x * 19001 + y * 31337 + x * y * 1171) & 131071).astype(np.int32)
    c1 = ((x * 51949 + y * 17027 + x * y * 3253 + 12345) & 131071).astype(np.int32)
    planes[0x100][:_CAPTURE_ROWS, :104] = (c0 - 65535).astype(np.float32) * np.float32(
        0.75
    )
    planes[0x104][:_CAPTURE_ROWS, :104] = (c1 - 65535).astype(np.float32) * np.float32(
        0.625
    )
    planes[0x11C][:_CAPTURE_ROWS, :104] = (
        (x * 349 + y * 607 + x * y * 43) & 511
    ).astype(np.float32) + np.float32(20.0)

    apply_color_noise(
        planes[0x70],
        planes[0xF8],
        planes[0x100],
        planes[0x104],
        planes[0x108],
        planes[0x10C],
        planes[0x11C],
        planes[0x120],
        radius=radius,
    )

    expected = _SYNTHETIC_HASHES[radius]
    assert {
        field: hashlib.sha256(planes[field].tobytes()).hexdigest() for field in expected
    } == expected


def test_replay_fails_closed_before_mutating_unsupported_calls():
    planes = _empty_planes()
    planes[0x11C].fill(np.float32(123.0))
    before = planes[0x11C].copy()

    with pytest.raises(ValueError, match="only captured radii"):
        replay_h1_radius10(
            planes[0x70],
            planes[0xF8],
            planes[0x100],
            planes[0x104],
            planes[0x11C],
            planes[0x120],
            width=102,
        )
    assert np.array_equal(planes[0x11C], before)

    with pytest.raises(ValueError, match="only captured radii"):
        apply_color_noise(
            planes[0x70],
            planes[0xF8],
            planes[0x100],
            planes[0x104],
            planes[0x108],
            planes[0x10C],
            planes[0x11C],
            planes[0x120],
            radius=3,
        )
    assert np.array_equal(planes[0x11C], before)

    with pytest.raises(ValueError, match="slot plane"):
        replay_h1_radius10(
            planes[0x70][:_CAPTURE_ROWS],
            planes[0xF8],
            planes[0x100],
            planes[0x104],
            planes[0x11C],
            planes[0x120],
        )
    assert np.array_equal(planes[0x11C], before)

    with pytest.raises(ValueError, match="must not overlap"):
        apply_color_noise_radius10(
            planes[0x70],
            planes[0xF8],
            planes[0x100],
            planes[0x104],
            planes[0x100],
            planes[0x10C],
            planes[0x11C],
            planes[0x120],
        )
    assert np.array_equal(planes[0x11C], before)
