"""Apply ICC v2 mft2 (lut16) colour transforms.

The FlexColor ICC profiles fall into three families:

* **Scanner input** (``Flextight_*``) — 3→3 channel mft2 with a 33 or 17-grid
  CLUT, 256/515-entry input tables and up to 4096-entry output tables. These
  are the sensor-correction LUTs that map raw CCD RGB into a working space.
* **Devicelink** (``Hasselblad_*GCR`` / ``*Skel``) — 4→3 (CMYK→RGB) and 3→4
  (RGB→CMYK) mft2 transforms for the print-rendering pipeline.
* **Working space** (``Hasselblad_RGB`` / ``Gray``) — matrix + TRC only, no CLUT.

This module extracts the full mft2 structure (3×3 matrix, input tables, CLUT,
output tables) and applies the standard ICC v2 pipeline:

    input → input-table → 3×3 matrix → CLUT → output-table → output

CLUT interpolation is n-linear (trilinear for 3 inputs, tetrahedral is not
needed since the ICC v2 spec specifies linear for mft2).
"""
import struct
from pathlib import Path

from .icc import ICC, s15f16


class MFT2:
    """A fully parsed ICC v2 ``mft2`` (lut16Type) tag.

    Attributes:
        in_ch:     number of input channels
        out_ch:    number of output channels
        grid:      CLUT grid points per input channel
        matrix:    3×3 list-of-lists (s15Fixed16 → float), or None if in_ch ≠ 3
        in_table:  list of in_ch lists, each input_entries uint16 values (0..65535)
        clut:      flat list of grid**in_ch * out_ch uint16 values (0..65535)
        out_table: list of out_ch lists, each output_entries uint16 values (0..65535)
    """

    def __init__(self, data, offset):
        d = data
        sig = d[offset:offset + 4]
        if sig != b"mft2":
            raise ValueError(f"not an mft2 tag at offset {offset}: {sig!r}")
        self.in_ch = d[offset + 8]
        self.out_ch = d[offset + 9]
        self.grid = d[offset + 10]
        # 3×3 matrix at offset 12 (9 × s15Fixed16, 36 bytes); only meaningful
        # when in_ch == 3, but always present in the binary layout.
        raw_matrix = struct.unpack(">9I", d[offset + 12:offset + 48])
        flat = [s15f16(v) for v in raw_matrix]
        self.matrix = [flat[0:3], flat[3:6], flat[6:9]] if self.in_ch == 3 else None
        in_entries, out_entries = struct.unpack(">HH", d[offset + 48:offset + 52])
        self.in_entries = in_entries
        self.out_entries = out_entries

        cursor = offset + 52
        # input tables: in_ch × in_entries × 2 bytes
        self.in_table = []
        for _ in range(self.in_ch):
            row = struct.unpack(f">{in_entries}H", d[cursor:cursor + 2 * in_entries])
            self.in_table.append(list(row))
            cursor += 2 * in_entries
        # CLUT: grid**in_ch × out_ch × 2 bytes
        n_cells = self.grid ** self.in_ch
        self.clut = list(struct.unpack(
            f">{n_cells * self.out_ch}H", d[cursor:cursor + 2 * n_cells * self.out_ch]))
        cursor += 2 * n_cells * self.out_ch
        # output tables: out_ch × out_entries × 2 bytes
        self.out_table = []
        for _ in range(self.out_ch):
            row = struct.unpack(f">{out_entries}H", d[cursor:cursor + 2 * out_entries])
            self.out_table.append(list(row))
            cursor += 2 * out_entries

    def _lookup_input(self, channel, value):
        """Input table lookup with linear interpolation. value is 0..65535."""
        tbl = self.in_table[channel]
        n = len(tbl)
        if n == 0:
            return value
        pos = value * (n - 1) / 65535.0
        i0 = int(pos)
        if i0 >= n - 1:
            return tbl[n - 1]
        frac = pos - i0
        return tbl[i0] + (tbl[i0 + 1] - tbl[i0]) * frac

    def _lookup_output(self, channel, value):
        """Output table lookup with linear interpolation. value is 0..65535."""
        tbl = self.out_table[channel]
        n = len(tbl)
        if n == 0:
            return value
        pos = value * (n - 1) / 65535.0
        i0 = int(pos)
        if i0 >= n - 1:
            return tbl[n - 1]
        frac = pos - i0
        return tbl[i0] + (tbl[i0 + 1] - tbl[i0]) * frac

    def _clut_cell(self, indices):
        """Return the out_ch values at a CLUT grid cell (list of int indices)."""
        stride = self.out_ch
        index = 0
        for k in range(self.in_ch):
            index = index * self.grid + indices[k]
        base = index * stride
        return self.clut[base:base + stride]

    def _interp_clut(self, coords):
        """N-linear CLUT interpolation. coords is a list of 0..65535 floats."""
        g = self.grid
        # map each coordinate to a fractional grid position
        positions = []
        for c in coords:
            pos = c / 65535.0 * (g - 1)
            pos = max(0.0, min(g - 1.0, pos))
            positions.append(pos)
        # base integer indices and fractional parts
        i0 = [int(p) for p in positions]
        i0 = [min(v, g - 2) for v in i0]  # clamp so i0+1 is valid
        fracs = [positions[k] - i0[k] for k in range(self.in_ch)]
        # iterate over all 2**in_ch corners
        n_corners = 1 << self.in_ch
        accum = [0.0] * self.out_ch
        for corner in range(n_corners):
            indices = []
            weight = 1.0
            for k in range(self.in_ch):
                bit = (corner >> k) & 1
                indices.append(i0[k] + bit)
                weight *= fracs[k] if bit else (1.0 - fracs[k])
            if weight == 0.0:
                continue
            cell = self._clut_cell(indices)
            for o in range(self.out_ch):
                accum[o] += weight * cell[o]
        return accum

    def apply(self, input_values):
        """Apply the full mft2 pipeline to a list of uint16 input values.

        Returns a list of float output values (0..65535 range).
        """
        if len(input_values) != self.in_ch:
            raise ValueError(f"expected {self.in_ch} inputs, got {len(input_values)}")
        # 1. input tables
        linear = [self._lookup_input(k, input_values[k]) for k in range(self.in_ch)]
        # 2. 3×3 matrix (only when in_ch == 3)
        if self.matrix is not None and self.in_ch == 3:
            m = self.matrix
            r, g, b = [v / 65535.0 for v in linear]
            nr = (m[0][0] * r + m[0][1] * g + m[0][2] * b) * 65535.0
            ng = (m[1][0] * r + m[1][1] * g + m[1][2] * b) * 65535.0
            nb = (m[2][0] * r + m[2][1] * g + m[2][2] * b) * 65535.0
            linear = [nr, ng, nb]
        # 3. CLUT interpolation
        clut_out = self._interp_clut(linear)
        # 4. output tables
        return [self._lookup_output(k, clut_out[k]) for k in range(self.out_ch)]


class ICCApply:
    """Apply an ICC profile's colour transform to RGB pixel data.

    For profiles with an A2B0 mft2 tag, the full LUT pipeline is used.
    For matrix-only profiles (no A2B0), the TRC → matrix path is used.
    """

    def __init__(self, path):
        self.icc = ICC(path)
        self._mft2 = None
        self._load_mft2()

    def _load_mft2(self):
        """Load the A2B0 mft2 tag if present."""
        raw = self.icc._raw_tags
        if b"A2B0" in raw:
            toff, _ = raw[b"A2B0"]
            if self.icc.data[toff:toff + 4] == b"mft2":
                self._mft2 = MFT2(self.icc.data, toff)
                return
        self._mft2 = None

    @property
    def has_clut(self):
        """True if the profile has an A2B0 mft2 CLUT transform."""
        return self._mft2 is not None

    def get_a2b_clut(self):
        """Return the parsed MFT2 object, or None if no CLUT."""
        return self._mft2

    def get_trc(self, channel="red"):
        """Return the TRC for a channel as a list of 0..1 floats.

        channel is 'red', 'green', 'blue', or 'gray'.
        """
        tag = {"red": "redTRC", "green": "greenTRC",
               "blue": "blueTRC", "gray": "grayTRC"}.get(channel)
        if tag is None or tag not in self.icc.tags:
            return None
        return self.icc.trc_table(tag)

    def get_matrix(self):
        """Return the 3×3 colorant matrix (rows R,G,B; cols X,Y,Z), or None."""
        return self.icc.rgb_to_xyz()

    def apply_rgb_to_lab(self, rgb):
        """Transform an RGB triplet (0..65535) through the profile.

        For CLUT profiles, applies the full mft2 pipeline.
        For matrix profiles, applies TRC → matrix (RGB → XYZ).

        Returns a list of output values (0..65535 for CLUT, or XYZ floats
        for matrix-only).
        """
        if self._mft2 is not None:
            return self._mft2.apply(list(rgb))
        # matrix-only path: TRC linearize, then matrix
        trc_r = self.get_trc("red")
        trc_g = self.get_trc("green")
        trc_b = self.get_trc("blue")
        matrix = self.get_matrix()
        if matrix is None:
            return list(rgb)
        # linearize each channel
        def lin(val, trc):
            if trc is None:
                return val / 65535.0
            n = len(trc)
            pos = val / 65535.0 * (n - 1)
            i0 = int(pos)
            if i0 >= n - 1:
                return trc[n - 1]
            frac = pos - i0
            return trc[i0] + (trc[i0 + 1] - trc[i0]) * frac
        r = lin(rgb[0], trc_r)
        g = lin(rgb[1], trc_g)
        b = lin(rgb[2], trc_b)
        # apply matrix
        x = matrix[0][0] * r + matrix[0][1] * g + matrix[0][2] * b
        y = matrix[1][0] * r + matrix[1][1] * g + matrix[1][2] * b
        z = matrix[2][0] * r + matrix[2][1] * g + matrix[2][2] * b
        return [x, y, z]

    def apply_image(self, pixels, width, height):
        """Apply the transform to a flat RGB pixel list.

        pixels is a flat list of uint16 values: [r0,g0,b0, r1,g1,b1, ...].
        Returns a flat list of output values with the same stride.
        """
        out = []
        stride = 3
        for i in range(0, len(pixels), stride):
            rgb = pixels[i:i + stride]
            transformed = self.apply_rgb_to_lab(rgb)
            out.extend(transformed)
        return out