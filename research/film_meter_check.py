"""Check repeatability on an existing local three-light inventory.

Use only aggregate results for sharing. The optional input cache contains
private thumbnails. The experiment never treats a camera set as a scanner.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

from research import film_meter, rgb_capture, rgb_preview


def _observation(paths):
    """Summarize at the same scale as the preview's strip detector."""
    import cv2

    image, info, saturated = rgb_capture.capture(paths)
    h, w = image.shape[:2]
    size = (w//6, h//6)
    try:
        area = rgb_preview.geometry(image, saturated=saturated)[1]
    except ValueError:
        area = {}
    return dict(small=cv2.resize(image, size, interpolation=cv2.INTER_AREA),
                mask=cv2.resize(saturated.astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0,
                wh=[w, h], area=json.dumps(area), info=json.dumps(info))


def _stats(points):
    """Frame-wise mean of three absolute log ratios to other frames' median."""
    if len(points) < 3:
        return None
    x = np.array(points)
    refs = np.stack([np.median(np.delete(x, i, axis=0), axis=0) for i in range(len(x))])
    error = np.abs(np.log2(x/refs)).mean(axis=1)
    return dict(frames=len(points), median_stops=round(float(np.median(error)), 5),
                p95_stops=round(float(np.percentile(error, 95)), 5))


def _flat_check(row, gains):
    """Use one roll's fields to correct the *other* roll's flat-field captures."""
    import cv2
    from research.rgb_validation import read_tiles

    before, after = [], []
    for i, channel in enumerate("RGB"):
        image, flags, _ = read_tiles(Path(row[channel]))
        values = image[..., i]
        field = cv2.resize(gains[..., i], values.shape[::-1], interpolation=cv2.INTER_AREA)
        keep = ~flags & (values > .01) & (values < .98)
        keep[:2] = keep[-2:] = keep[:, :2] = keep[:, -2:] = False
        if keep.mean() < .8:
            raise ValueError("too little unclipped flat field")
        for target, signal in ((before, values), (after, values*field)):
            target.append(round(float(100*np.std(np.log(signal[keep]))), 4))
    return dict(before=before, after=after)


def _reference_check(refs, photos):
    """The two end frames appear to be repeats. Count as one reference."""
    result = {}
    for i, key in enumerate(("prior", "meter")):
        center = np.array(refs)[:, i]
        targets = center.mean(axis=0)
        cases = np.array(photos)[:, i]
        errors = np.abs(np.log2(cases/targets))
        result[key] = dict(center_bases=center.round(6).tolist(),
                           reference_repeat_pct=(100*np.abs(center[0]/center[1]-1)).round(4).tolist(),
                           median_abs_channel_stops=np.median(errors, axis=0).round(5).tolist(),
                           median_stops=round(float(np.median(errors.mean(axis=1))), 5),
                           p95_stops=round(float(np.percentile(errors.mean(axis=1), 95)), 5))
    return dict(test="Candidate blank film in two similar end captures from one named Sony roll. "
                 "Compare the central half of the width and height in each pipeline's own space. "
                 "No X5 measurements.", frames=len(photos), **result)


def run(inventory, cache=None):
    rows = json.loads(Path(inventory).read_text())
    counts = Counter()
    records = []
    groups = defaultdict(list)
    fields = {}
    references = []
    comparisons = []
    for k, row in rows.items():
        label = row["Group"]
        if label.endswith(" flat"):
            counts["reference_sets"] += 1
            continue
        if row["Response check"] == "outside response range":
            counts["outside_camera_fit"] += 1
            continue
        paths = [Path(row[c]) for c in "RGB"]
        if label not in fields:
            fields[label] = film_meter.discover(paths, row["Camera"])
        gains = fields[label]
        source = Path(cache)/f"{int(k):03d}.npz" if cache else None
        if source is None or not source.exists():
            try:
                data = _observation(paths)
            except ValueError:
                counts["capture_rejected"] += 1
                continue
        else:
            with np.load(source, allow_pickle=False) as frame:
                data = dict(frame)
        a, mask = data["small"], data["mask"]
        original = a
        area = json.loads(str(data["area"]))
        old = area.get("base_rgb")
        registration = json.loads(str(data["info"]))["registration"]
        if gains is not None:
            a = film_meter.correct(a, gains, registration, data["wh"])
        base, details = film_meter.estimate(a, mask)
        if label == "Sony named 2026-12-07-01":
            if int(k) in (74, 75):
                h, w = mask.shape
                patch = np.s_[h//4:3*h//4, w//4:3*w//4]
                if np.any(mask[patch]):
                    raise ValueError("unexpected clipped reference")
                references.append([np.median(v[patch], axis=(0, 1)) for v in (original, a)])
            elif old is not None and base is not None:
                comparisons.append([old, base])
        previous = ("strip" if area.get("edge_matches") else "percentile" if old else "failed")
        state = ("multiple" if len(details.get("used", [])) > 1 else "single" if base is not None
                 else "fallback" if old else "failed")
        counts[state] += 1
        groups[label].append((state, old, base))
        records.append((previous, state))
    runs = {}
    for label, values in groups.items():
        # Only the named rolls have unambiguous roll membership. A date folder
        # can mix originals, lighting, stock, exposure and film development.
        if label == "Fuji Pro Image 100" or label.startswith("Sony named"):
            paired = [(x,y) for _, x,y in values if x is not None and y is not None]
            runs[label] = dict(counts=dict(Counter(t[0] for t in values)),
                               prior=_stats([x for x, _ in paired]),
                               meter=_stats([y for _, y in paired]))
    refs = [v for v in rows.values() if v["Group"].endswith(" flat")]
    tests = []
    for row in refs:
        for donor in refs:
            if row is donor:
                continue
            gains = fields.get(donor["Group"].removesuffix(" flat"))
            if gains is not None:
                tests.append(_flat_check(row, gains))
    return dict(scope="Strip detection on 6x area-reduced previews. Relative flat correction resampled "
                "on this grid when present. Camera repeatability in stops, not scanner accuracy.",
                inventory=len(rows), counts=dict(counts),
                transition={name: dict(Counter(b for a, b in records if a == name))
                            for name in ("strip","percentile","failed")},
                named_runs=runs, flat_cross_checks_100_std_log=tests,
                end_frames=_reference_check(references, comparisons)
                if len(references) == 2 and comparisons else None)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inventory", type=Path)
    print(json.dumps(run(p.parse_args().inventory), indent=2, allow_nan=False))
