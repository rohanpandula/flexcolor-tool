"""Compare possible X5 code curves on one archival film base, and export a trial.

This is exploratory. Power 2.2 was chosen after inspecting this frame.
The exposure anchor uses red from this same base. No output is a calibrated
X5 profile, a camera-specific lab measurement or a matched image comparison.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from flexcolor.density import TRANSMISSION, read_station
from flexcolor.x5_chart import X5_SHA256
from research.fit_density import _fit_target, preset
from research.sample_skier import sample_chart
from research.spectral_station import GRID, sony_table, weights
from research.superia_check import observe, reference, score
from research.unpaired_spectra import _NM, _normalized

LABEL = "ILCE-7CR proxy to inferred Flextight transmission / digitized Skier / Kodak UltraMax 400"
POWER = 2.2


def observer():
    report = json.loads(Path(__file__).with_name("scanner_spectra.json").read_text())
    model = report["sensitivity_by_smoothing"]["1.0"]
    if (report["x5_sha256"] != X5_SHA256
            or report["wavelengths_nm"] != _NM[4:-8].tolist()):
        raise ValueError("expected X5/949 response on 400..710 nm in 10 nm increments")
    return np.pad(_normalized(np.asarray(model["weights_rgb_by_nm"])), ((0, 0), (4, 8)))


def build(sony, chart, settings, pdf, fff):
    measured, _ = observe(fff)
    scanner = observer()
    signals = reference(pdf) @ scanner.T
    trials = {}
    for power in (1., 1.8, 2., 2.2, 2.4):
        trials[str(power)] = score(signals**(1/power), measured)
    gain = measured[0]/(signals[0, 0]**(1/POWER)*16383)
    camera = _normalized(weights(sony_table(sony), sample_chart(chart, GRID)))
    _, base, mid = preset(settings)
    model = _fit_target(camera, base, mid, LABEL, scanner)
    model.update(format=TRANSMISSION, power=POWER, gain=round(float(gain), 12),
                 scanner_sha256=X5_SHA256, transmission_base=model.pop("xyz_base"),
                 transmission_mid=model.pop("xyz_mid"))
    report = {
        "limits": "One Superia base only. Power selected after inspecting this frame, red matched by design. No independent validation of this encoding, other stock or image pixels.",
        "method": "Normalize the three effective weight functions to unit integral before multiplying by transmission. Trial powers applied before the existing inversion engine.",
        "base_signal": signals[0].round(8).tolist(), "observed_rgb14": measured.tolist(),
        "trial_powers": trials, "selected_for_experiment": POWER, "gain_from_red": model["gain"],
        "transfer_to_ultramax": "Untested across these stocks. No observed Superia base was used as an UltraMax color reference.",
    }
    return model, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sony", "chart", "settings", "pdf", "fff"):
        parser.add_argument(name, type=Path)
    parser.add_argument("-o", "--output", type=Path)
    args = parser.parse_args()
    result, report = build(args.sony, args.chart, args.settings, args.pdf, args.fff)
    if args.output:
        if args.output.suffix.lower() != ".json":
            parser.error("choose a new JSON file")
        contents = json.dumps(result, indent=2, allow_nan=False)+"\n"
        with TemporaryDirectory() as folder:
            temp = Path(folder)/"station.json"
            temp.write_text(contents)
            read_station(temp)
        with args.output.open("x") as f:
            f.write(contents)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
