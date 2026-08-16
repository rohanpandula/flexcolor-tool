"""Parse the ICC profiles shipped with FlexColor.

The installer carries 15 ICC files alongside the film plists: per-sensor
input profiles (``Flextight_2848/343/X1_848_646/X5_949``), the working
spaces (``Hasselblad_RGB``/``Gray``), and a family of *devicelink* profiles
(``Hasselblad_250GCR_40K90`` …) — the last group is the actual fixed color
transform the engine composes when it renders a scan.

The film plists reference these by name (``InputProfile``/``RGBProfile``/
``CMYKProfile``); this module makes the referenced profiles inspectable:
header/class/PCS, tag inventory, colorant matrices, TRC curves (``curv``
identity/gamma/table and ``para`` parametric), and the structure of any
A2B/B2A LUTs (type, channels, CLUT grid, table sizes).

ICC files may appear with a ``_1`` suffix (repeated CAB names) — pass any
path, the parser ignores the suffix.
"""
import hashlib
import struct
from pathlib import Path

# profile classes / colour spaces seen in the wild
CLASSES = {
    b"scnr": "input", b"mntr": "display", b"prtr": "output",
    b"link": "devicelink", b"spac": "colorspace", b"abst": "abstract",
    b"nmcl": "named-color",
}

TAG_NAMES = {
    b"A2B0": "AToB0", b"A2B1": "AToB1", b"A2B2": "AToB2",
    b"B2A0": "BToA0", b"B2A1": "BToA1", b"B2A2": "BToA2",
    b"rXYZ": "redColorant", b"gXYZ": "greenColorant", b"bXYZ": "blueColorant",
    b"rTRC": "redTRC", b"gTRC": "greenTRC", b"bTRC": "blueTRC",
    b"kTRC": "grayTRC",
    b"wtpt": "mediaWhite", b"bkpt": "mediaBlack", b"chad": "chad",
    b"desc": "description", b"cprt": "copyright",
    b"lumi": "luminance", b"view": "viewingCond",
}


def s15f16(v):
    """ICC s15Fixed16 -> float."""
    return struct.unpack(">i", struct.pack(">I", v))[0] / 65536.0


def u8f8(v):
    """ICC u8Fixed8 gamma -> float."""
    return v / 256.0


class ICC:
    """A parsed ICC profile."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        if len(self.data) < 128 or self.data[36:40] != b"acsp":
            raise ValueError(f"{self.path}: not an ICC profile (no acsp)")
        self.header = self._parse_header()
        self.tags = self._parse_tags()

    # -- header ---------------------------------------------------------
    def _parse_header(self):
        d = self.data
        h = {
            "size": struct.unpack(">I", d[0:4])[0],
            "cmm": d[4:8].decode("latin1").strip(),
            "version": f"{d[8]}.{d[9] >> 4}",
            "class": CLASSES.get(d[12:16], d[12:16].decode("latin1", "replace")),
            "color_space": d[16:20].decode("latin1").strip(),
            "pcs": d[20:24].decode("latin1").strip(),
            "signature": d[36:40].decode("latin1"),
            "platform": d[40:44].decode("latin1").strip(),
            "manufacturer": d[48:52].decode("latin1", "replace").strip(),
            "model": d[52:56].decode("latin1", "replace").strip(),
            "rendering_intent": struct.unpack(">I", d[64:68])[0],
            "illuminant": tuple(s15f16(v) for v in struct.unpack(">3I", d[68:80])),
            "md5_matches": self._check_md5(),
        }
        return h

    def _check_md5(self):
        """True if the header MD5 (bytes 84-99) verifies, None if unset.

        Per ICC spec the ID is computed over the profile with bytes 44-47
        (flags), 64-67 (rendering intent) and 84-99 (the ID itself) zeroed.
        """
        stored = self.data[84:100]
        if stored == b"\0" * 16:
            return None
        buf = bytearray(self.data[:self.header_size_if_valid()])
        for rng in ((44, 48), (64, 68), (84, 100)):
            buf[rng[0]:rng[1]] = b"\0" * (rng[1] - rng[0])
        return hashlib.md5(bytes(buf)).hexdigest().encode() == stored

    def header_size_if_valid(self):
        n = struct.unpack(">I", self.data[0:4])[0]
        return n if 0 < n <= len(self.data) else len(self.data)

    # -- tags ------------------------------------------------------------
    def _parse_tags(self):
        n = struct.unpack(">I", self.data[128:132])[0]
        tags = {}
        self._raw_tags = {}
        for i in range(n):
            off = 132 + 12 * i
            sig, toff, tsize = struct.unpack(">4sII", self.data[off:off + 12])
            self._raw_tags[sig] = (toff, tsize)
            name = TAG_NAMES.get(sig, sig.decode("latin1", "replace").strip())
            tags[name] = self._parse_value(sig, toff, tsize)
        return tags

    def _parse_value(self, sig, off, size):
        d = self.data
        t = d[off:off + 4]
        try:
            if t == b"desc":                       # v2 text description
                cnt = struct.unpack(">I", d[off + 8:off + 12])[0]
                return d[off + 12:off + 12 + cnt].split(b"\0")[0].decode("latin1")
            if t == b"mluc":                        # v4 multi-localized
                recs, reclen = struct.unpack(">II", d[off + 8:off + 16])
                out = []
                for i in range(min(recs, 12)):
                    ro = off + 20 + 12 * i
                    _, strlen, strOff = struct.unpack(">III", d[ro:ro + 12])
                    s = d[off + strOff:off + strOff + strlen]
                    out.append(s.decode("utf-16-be", "replace").strip())
                return out[0] if out else ""
            if t == b"text":
                return d[off + 8:off + size].split(b"\0")[0].decode("latin1")
            if t == b"XYZ ":
                return tuple(s15f16(v) for v in struct.unpack(">3I", d[off + 8:off + 20]))
            if t == b"curv":
                cnt = struct.unpack(">I", d[off + 8:off + 12])[0]
                if cnt == 0:
                    return {"kind": "identity"}
                if cnt == 1:
                    g = struct.unpack(">H", d[off + 12:off + 14])[0]
                    return {"kind": "gamma", "gamma": u8f8(g)}
                vals = struct.unpack(f">{cnt}H", d[off + 12:off + 12 + 2 * cnt])
                return {"kind": "table", "count": cnt, "min": min(vals) / 65535.0,
                        "max": max(vals) / 65535.0}
            if t == b"para":
                fn = struct.unpack(">H", d[off + 8:off + 10])[0]
                npar = (0, 1, 3, 4, 7)[fn] if fn < 5 else 0
                pars = [s15f16(v) for v in
                        struct.unpack(f">{npar}i", d[off + 12:off + 12 + 4 * npar])]
                return {"kind": "parametric", "fn": fn, "params": pars}
            if t in (b"mft1", b"mft2"):            # lut8 / lut16
                inch, outch, grid, _pad = d[off + 8], d[off + 9], d[off + 10], d[off + 11]
                info = {"kind": "lut8" if t == b"mft1" else "lut16",
                        "in": inch, "out": outch, "grid": grid}
                if t == b"mft2":
                    ie, oe = struct.unpack(">HH", d[off + 48:off + 52])
                    info.update({"input_entries": ie, "output_entries": oe})
                else:
                    info.update({"input_entries": 256, "output_entries": 256})
                nclut = grid ** inch
                info["clut_cells"] = nclut
                return info
            if t in (b"mAB ", b"mBA "):            # lutAToB / lutBToA
                inch, outch = d[off + 8], d[off + 9]
                offs = struct.unpack(">6I", d[off + 24:off + 48])
                parts = ["B", "matrix", "M", "CLUT", "A"]
                return {"kind": "AToB" if t == b"mAB " else "BToA",
                        "in": inch, "out": outch,
                        "present": [p for p, o in zip(parts, offs) if o]}
        except (struct.error, IndexError):
            pass
        return {"kind": "raw", "type": t.decode("latin1", "replace").strip(),
                "size": size}

    # -- conveniences ------------------------------------------------------
    def trc_table(self, tag="redTRC"):
        """Return the full TRC as a list of 0..1 floats (identity/gamma/table).

        Only ``curv`` tags; ``para`` curves raise ValueError (none ship here).
        """
        t = self.tags.get(tag)
        if t is None:
            raise KeyError(tag)
        if t["kind"] == "identity":
            return None
        if t["kind"] == "gamma":
            g = t["gamma"]
            return [((i / 255.0) ** (1 / g)) for i in range(256)]
        # find the raw tag again to pull the full table
        for sig, (toff, tsize) in self._raw_tags.items():
            if self.data[toff:toff + 4] == b"curv" and TAG_NAMES.get(sig) == tag:
                cnt = struct.unpack(">I", self.data[toff + 8:toff + 12])[0]
                vals = struct.unpack(f">{cnt}H", self.data[toff + 12:toff + 12 + 2 * cnt])
                return [v / 65535.0 for v in vals]
        raise ValueError(f"{tag}: not a curv tag")

    def rgb_to_xyz(self):
        """The colorant matrix (rows = R,G,B columns) if present."""
        try:
            r = self.tags["redColorant"]
            g = self.tags["greenColorant"]
            b = self.tags["blueColorant"]
        except KeyError:
            return None
        return [list(r), list(g), list(b)]

    @property
    def description(self):
        return self.tags.get("description", "")

    def summary(self):
        h = self.header
        s = {
            "file": strip_suffix(self.path.name),
            "version": h["version"], "class": h["class"],
            "space": h["color_space"], "pcs": h["pcs"],
            "manufacturer": h["manufacturer"],
            "description": self.description,
            "md5_ok": h["md5_matches"],
        }
        for k in ("redColorant", "greenColorant", "blueColorant",
                  "mediaWhite", "chad"):
            if k in self.tags:
                s[k] = self.tags[k]
        for k in ("redTRC", "greenTRC", "blueTRC", "grayTRC"):
            if k in self.tags:
                s[k] = self.tags[k]
        for k in ("AToB0", "AToB1", "BToA0", "BToA1"):
            if k in self.tags:
                s[k] = self.tags[k]
        return s


def strip_suffix(name):
    """'Flextight_343_v2.icc_1' -> 'Flextight_343_v2.icc' (repeated CAB names)."""
    p = Path(name)
    m = p.suffix.split("_")[0]
    return f"{p.stem}{m}"
