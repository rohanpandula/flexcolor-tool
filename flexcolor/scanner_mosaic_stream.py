"""Bounded-memory exact output for the admitted large B4C3 cells."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import tempfile
from typing import Iterator

import numpy as np

from . import scanner_render
from .scanner_fff import UnsupportedFFF


# These are geometry proofs, not a formula for arbitrary scanner frames.
PROVEN_STREAMING_SIZES = frozenset({
    (640, 480),
    (1024, 1024),
    (1024, 1026),
    (1024, 1248),
    (1024, 1250),
    (1024, 2510),
    (1026, 1024),
    (1026, 1026),
    (1472, 1472),
    (2048, 2510),
})
_PROVEN_VERTICAL_HEIGHTS = frozenset(
    height for _width, height in PROVEN_STREAMING_SIZES
)


@dataclass(frozen=True)
class _VerticalBand:
    owner_start: int
    owner_stop: int
    request_start: int
    request_stop: int
    process_start: int
    process_stop: int
    rows_per_correction_call: int


@dataclass(frozen=True)
class _StreamContext:
    geometry: tuple[int, int, int, int, int, int]
    width: int
    height: int
    film_curve: int
    exposure: float


def _vertical_bands(height: int) -> tuple[_VerticalBand, ...]:
    """Return the frozen native request/owner schedule for one proven height."""
    if height not in _PROVEN_VERTICAL_HEIGHTS:
        raise UnsupportedFFF(
            f"no exact streaming schedule for B4C3 height {height}"
        )
    count = min(8, height // 250 + 1)
    quotient = height // count
    bands = []
    for index in range(count):
        owner_start = index * quotient
        owner_stop = (index + 1) * quotient if index < count - 1 else height
        request_start = 0 if index == 0 else owner_start - 20
        request_stop = height if index == count - 1 else owner_stop + 20

        # Native descriptor construction aligns each worker's processing
        # origin down to four rows.  Correction still receives exactly the
        # native request below, so the extra rows are processing halo only.
        process_start = request_start & ~3
        process_stop = min(height, (request_stop + 1) & ~1)
        bands.append(_VerticalBand(
            owner_start=owner_start,
            owner_stop=owner_stop,
            request_start=request_start,
            request_stop=request_stop,
            process_start=process_start,
            process_stop=process_stop,
            rows_per_correction_call=(request_stop - request_start + 24) // 25,
        ))
    return tuple(bands)


def _stream_context(fff) -> _StreamContext:
    """Validate through the exact renderer, then select a frozen stream cell."""
    geometry = scanner_render.validate_supported(fff)
    full_w, full_h, left, top, right, bottom = geometry
    width, height = full_w - left - right, full_h - top - bottom
    if (width, height) not in PROVEN_STREAMING_SIZES:
        raise UnsupportedFFF(
            f"no exact bounded-memory B4C3 renderer for {width}x{height}"
        )
    correction = fff.settings["ImageCorrection"]
    curve_gamma_film = (
        correction.get("FilmCurve", 0),
        correction.get("Gamma", 0.0),
        correction["FilmType"],
    )
    if curve_gamma_film != (2, 2.2, 1):
        # validate_supported currently enforces this for every stream cell. Keep
        # the streaming boundary independently fail-closed if that changes.
        raise UnsupportedFFF(
            "bounded-memory B4C3 rendering requires the proven "
            "FilmCurve 2 / Gamma 2.2 / FilmType 1 cell"
        )
    return _StreamContext(
        geometry=geometry,
        width=width,
        height=height,
        film_curve=2,
        exposure=correction.get("EV", 1.0),
    )


def _iter_corrected_rgb16(fff, context: _StreamContext) -> Iterator[np.ndarray]:
    """Yield ordered native-owner RGB16 bands after raw color correction."""
    for band in _vertical_bands(context.height):
        process_height = band.process_stop - band.process_start
        descriptor = scanner_render.ap_filter(
            scanner_render.rebuild_native_descriptor(
                fff.mosaic_u16,
                context.geometry,
                active_y=band.process_start,
                active_width=context.width,
                active_height=process_height,
            )
        )
        process_rgb16 = np.empty(
            (process_height, context.width, 3), dtype=np.uint16,
        )
        for x in range(0, context.width, 480):
            input_width = min(512, descriptor.shape[1] - x)
            process_rgb16[:, x:x + input_width - 32] = (
                scanner_render._render_descriptor_rgb16(
                    descriptor[:, x:x + input_width], context.exposure,
                )
            )

        # The extra row used to retain Bayer phase is not part of native's
        # correction callback. Preserve its exact request height and chunking,
        # then discard both processing and graph halos at the owner boundary.
        request_rgb16 = process_rgb16[
            band.request_start - band.process_start:
            band.request_stop - band.process_start
        ]
        corrected = scanner_render.correct_rgb16(
            request_rgb16,
            context.film_curve,
            rows_per_call=band.rows_per_correction_call,
        )
        yield corrected[
            band.owner_start - band.request_start:
            band.owner_stop - band.request_start
        ]


def iter_x5_rgb14(fff) -> Iterator[np.ndarray]:
    """Yield ordered corrected-X5 RGB14 owner bands without a full output."""
    context = _stream_context(fff)
    for corrected in _iter_corrected_rgb16(fff, context):
        yield (corrected >> 2).astype(np.uint16, copy=False)


def iter_rgb8(fff) -> Iterator[np.ndarray]:
    """Yield ordered exact FlexColor RGB8 owner bands without a full output."""
    context = _stream_context(fff)
    for corrected in _iter_corrected_rgb16(fff, context):
        yield scanner_render.rgb8_tail(corrected, 2.2, 1)


def iter_x5_rgb14_and_rgb8(fff) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield both output boundaries from one demosaic pass per owner band."""
    context = _stream_context(fff)
    for corrected in _iter_corrected_rgb16(fff, context):
        yield (
            (corrected >> 2).astype(np.uint16, copy=False),
            scanner_render.rgb8_tail(corrected, 2.2, 1),
        )


def _fixed_row_blocks(
    bands: Iterator[np.ndarray],
    *,
    shape: tuple[int, int, int],
    dtype,
    rows_per_block: int,
) -> Iterator[np.ndarray]:
    """Reblock variable-height owner bands into fixed TIFF strips."""
    if type(rows_per_block) is not int or rows_per_block <= 0:
        raise ValueError("rows_per_block must be a positive integer")
    height, width, channels = shape
    carry = None
    emitted = 0
    for band in bands:
        array = np.asarray(band, dtype=dtype)
        if array.ndim != 3 or array.shape[1:] != (width, channels):
            raise ValueError(
                f"stream band shape {array.shape} does not match "
                f"{(width, channels)}"
            )
        if emitted + (0 if carry is None else carry.shape[0]) + array.shape[0] > height:
            raise ValueError("stream contains more rows than its declared shape")
        start = 0
        if carry is not None:
            needed = rows_per_block - carry.shape[0]
            if array.shape[0] < needed:
                carry = np.concatenate((carry, array), axis=0)
                continue
            block = np.concatenate((carry, array[:needed]), axis=0)
            emitted += block.shape[0]
            yield block
            carry = None
            start = needed
        while start + rows_per_block <= array.shape[0]:
            block = np.ascontiguousarray(array[start:start + rows_per_block])
            emitted += block.shape[0]
            yield block
            start += rows_per_block
        if start < array.shape[0]:
            carry = np.array(array[start:], copy=True)
    if carry is not None:
        emitted += carry.shape[0]
        yield carry
    if emitted != height:
        raise ValueError(f"stream contains {emitted} rows; expected {height}")


def _write_tiff(
    destination,
    bands: Iterator[np.ndarray],
    *,
    shape: tuple[int, int, int],
    dtype,
    rows_per_block: int,
) -> None:
    """Write one uncompressed RGB TIFF through a recoverable sibling file."""
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("scanner output needs tifffile") from error
    if type(rows_per_block) is not int or rows_per_block <= 0:
        raise ValueError("rows_per_block must be a positive integer")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        prefix=f".{destination.name}.", suffix=".tmp.tif",
        dir=destination.parent, delete=False,
    )
    temporary = Path(handle.name)
    handle.close()
    try:
        tifffile.imwrite(
            temporary,
            data=_fixed_row_blocks(
                bands, shape=shape, dtype=dtype,
                rows_per_block=rows_per_block,
            ),
            shape=shape,
            dtype=dtype,
            photometric="rgb",
            planarconfig="contig",
            rowsperstrip=rows_per_block,
            compression=None,
            metadata=None,
        )
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def write_x5_rgb14(fff, destination, rows_per_block: int = 64) -> None:
    """Atomically stream one admitted B4C3 cell as corrected-X5 RGB14 TIFF."""
    context = _stream_context(fff)
    bands = (
        (corrected >> 2).astype(np.uint16, copy=False)
        for corrected in _iter_corrected_rgb16(fff, context)
    )
    _write_tiff(
        destination,
        bands,
        shape=(context.height, context.width, 3),
        dtype=np.uint16,
        rows_per_block=rows_per_block,
    )


def write_rgb8(fff, destination, rows_per_block: int = 64) -> None:
    """Atomically stream one admitted B4C3 cell as exact FlexColor RGB8 TIFF."""
    context = _stream_context(fff)
    bands = (
        scanner_render.rgb8_tail(corrected, 2.2, 1)
        for corrected in _iter_corrected_rgb16(fff, context)
    )
    _write_tiff(
        destination,
        bands,
        shape=(context.height, context.width, 3),
        dtype=np.uint8,
        rows_per_block=rows_per_block,
    )


def write_x5_rgb14_and_rgb8(
    fff,
    x5_destination,
    rgb8_destination,
    rows_per_block: int = 64,
) -> None:
    """Write both boundaries with one demosaic pass and two atomic sinks."""
    x5_destination = Path(x5_destination)
    rgb8_destination = Path(rgb8_destination)
    if os.path.abspath(x5_destination) == os.path.abspath(rgb8_destination):
        raise ValueError("corrected-X5 and RGB8 outputs must use different paths")
    context = _stream_context(fff)
    shape = (context.height, context.width, 3)
    x5_bands = (
        (corrected >> 2).astype(np.uint16, copy=False)
        for corrected in _iter_corrected_rgb16(fff, context)
    )
    _write_tiff(
        x5_destination,
        x5_bands,
        shape=shape,
        dtype=np.uint16,
        rows_per_block=rows_per_block,
    )

    # rgb8_tail begins by shifting corrected RGB16 down two bits. Reading the
    # just-written RGB14 boundary and shifting it back therefore loses nothing
    # observable while avoiding a second multi-pass demosaic.
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("scanner output needs tifffile") from error
    x5 = tifffile.memmap(x5_destination, mode="r")
    if x5.shape != shape or x5.dtype != np.uint16:
        raise ValueError("corrected-X5 stream produced an unexpected TIFF layout")

    def rgb8_bands():
        for start in range(0, context.height, rows_per_block):
            stop = min(start + rows_per_block, context.height)
            corrected = (np.asarray(x5[start:stop]) << 2).astype(
                np.uint16, copy=False,
            )
            yield scanner_render.rgb8_tail(corrected, 2.2, 1)

    _write_tiff(
        rgb8_destination,
        rgb8_bands(),
        shape=shape,
        dtype=np.uint8,
        rows_per_block=rows_per_block,
    )
