"""CLI for flexcolor: summarize profiles and apply a film curve to an image."""
import argparse
from pathlib import Path
import sys


def _camera_calibration_options(parser):
    parser.add_argument("--x5-calibration", metavar="FILE",
                        help="versioned camera-density to corrected-X5 JSON model")
    parser.add_argument("--rig-id",
                        help="physical rig ID required by the X5 calibration")
    parser.add_argument(
        "--linear-preprocessing-revision", metavar="TOKEN",
        help=(
            "upstream producer/converter revision for calibrated linear TIFF "
            "or LinearRaw DNG input"
        ),
    )
    p_base = parser.add_mutually_exclusive_group()
    p_base.add_argument("--film-base", nargs=3, type=float,
                        metavar=("R", "G", "B"),
                        help="measured clear-film linear RGB")
    p_base.add_argument("--base-rect", nargs=4, type=int,
                        metavar=("X", "Y", "WIDTH", "HEIGHT"),
                        help="clear-film patch in adapter output coordinates")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="flexcolor",
        description="Parse/apply Hasselblad FlexColor film profiles & LUTs")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_profile = sub.add_parser("profiles", help="summarize per-film profiles in a dir")
    p_profile.add_argument("dir", help="folder of *.xml film profiles")
    p_profile.add_argument("--expand", action="store_true",
                           help="print the full Gradient point lists")

    p_sum = sub.add_parser("lut", help="summary of a LUTTable color profile")
    p_sum.add_argument("lut_xml")

    p_single = sub.add_parser("profile", help="summary of a single film profile")
    p_single.add_argument("profile")

    p_apply = sub.add_parser("apply", help="apply a film profile's curves to an image")
    p_apply.add_argument("profile")
    p_apply.add_argument("image")
    p_apply.add_argument("-o", "--out", required=True)

    p_render = sub.add_parser("render",
        help="run the recovered FlexColor pipeline on a linear negative scan")
    p_render.add_argument("profile")
    p_render.add_argument("image")
    p_render.add_argument("-o", "--out", required=True)
    p_render.add_argument("--lut", help="optional LUTTable*.xml for sensor chain")

    p_detect = sub.add_parser(
        "detect-film", help="estimate positive or color negative from a scanner FFF preview",
        description="Read-only estimate for color film. Black-and-white cannot be detected.",
    )
    p_detect.add_argument("image", help="direct scanner FFF with a reduced RGB16 preview")

    p_auto = sub.add_parser(
        "auto-negative", help="estimate levels and optionally write a positive preview",
        description="Experimental automatic preview of one transmission negative. "
                    "Omit -o to print the measurements only. No saved levels are used.",
    )
    p_auto.add_argument("image", help="direct scanner FFF, linear TIFF, ARW or DNG")
    p_auto.add_argument("-o", "--out", help="new RGB8 or gray8 PNG/TIFF (never overwritten)")
    p_auto.add_argument("--input-space", choices=("linear-rgb", "scanner-x5-rgb14"),
                        help="required for TIFF. Camera mapping is estimated unless calibrated")
    auto_area = p_auto.add_mutually_exclusive_group()
    auto_area.add_argument("--whole-frame", action="store_true",
                           help="include camera or linear input borders in measurements")
    _camera_calibration_options(p_auto)
    unpaired = p_auto.add_mutually_exclusive_group()
    unpaired.add_argument("--density-x5", nargs=2, metavar=("STATION_JSON", "X5_ICC"),
                          help="estimate X5 codes through a film and copy-light density model")
    p_auto.add_argument("--monotone-x5", action="store_true",
                        help="use an experimental monotone ICC response with --density-x5")
    p_auto.add_argument("--white-gate", metavar="EMPTY_ARW",
                        help="separate same-exposure empty white holder for --density-x5")
    unpaired.add_argument("--unpaired-x5", nargs=2, metavar=("SONY_DCP", "X5_ICC"),
                        help="estimate X5-like codes from ILCE-7CR ARW and two profiles")
    p_auto.add_argument("--light-k", type=int,
                        help="unpaired profile interpolation in kelvin (default 5500)")
    p_auto.add_argument("--rim-color", nargs=2, type=float, metavar=("R/G", "B/G"),
                        help="allow one stable strip matching the raw film color on this roll")
    p_auto.add_argument("--film-base-xyz", nargs=3, type=float, metavar=("X", "Y", "Z"),
                        help="unpaired film-base transmittance relative to D50 on each axis")
    p_auto.add_argument("--film-mid-ratio", nargs=3, type=float, metavar=("R", "G", "B"),
                        help="camera midtone / clear film ratios for the --film-mid-xyz reference")
    balance = p_auto.add_mutually_exclusive_group()
    balance.add_argument("--film-mid-xyz", nargs=3, type=float, metavar=("X", "Y", "Z"),
                         help="unpaired neutral density reference, same scale as --film-base-xyz")
    balance.add_argument("--gray-rgb", type=int, nargs=3, metavar=("R", "G", "B"),
                         help="set the three Gray inputs (1..255) instead of estimating them")
    balance.add_argument("--neutral-rect", nargs=4, type=int,
                         metavar=("X", "Y", "WIDTH", "HEIGHT"),
                         help="replace Gray from a neutral patch in full source coordinates")
    balance.add_argument("--chart-midtones", metavar="XYZ_STATION_JSON",
                         help="use a matching monotone chart midpoint for a transmission preview")
    balance.add_argument("--stock-midtones", action="store_true",
                         help="use the modeled stock midpoint without three-tone scene refinement")
    balance.add_argument("--keep-midtones", action="store_true",
                        help="skip estimated midtone balance on plain camera or linear color")
    p_auto.add_argument("--rotate", type=int, default=0, choices=(0, 90, 180, 270),
                        help="clockwise output rotation after analysis")
    auto_area.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "WIDTH", "HEIGHT"),
                        help="analyze and export this full-resolution rectangle only")
    p_auto.add_argument("--monochrome", action="store_true",
                        help="black-and-white film scanned as three channels")
    p_auto.add_argument("--tone-profile", metavar="XML_OR_FFF",
                        help="reuse negative tone fields only, including Gray, from a setup or scan")
    p_auto.add_argument("--use-fff-preview", action="store_true",
                        help="measure reduced scanner RGB16 and apply to the full scan")
    p_auto.add_argument("--method", choices=("spatial", "histogram", "capture"), default="spatial",
                        help="3x3 extremes (default), 256-bin histogram or simulated scanner capture")
    for edge in ("shadow", "highlight"):
        p_auto.add_argument(f"--auto-{edge}", type=int, default=0, metavar="PERCENT",
                            help=f"{edge} adjustment (default 0, histogram uses 0.8%% tail at 0)")
        p_auto.add_argument(f"--keep-{edge}-cast", action="store_true",
                            help=f"share one {edge} across RGB channels")

    p_invert = sub.add_parser("invert",
        help="invert linear transmission, Sony RAW, or an RGB-light RAW triplet")
    p_invert.add_argument("inputs", nargs="+",
                          help="one linear TIFF/ARW/DNG, or three RGB-light RAWs")
    p_invert.add_argument("-o", "--out", required=True)
    p_invert.add_argument("--rgb-lights", action="store_true",
                          help="treat three RAWs as sequential red/green/blue illumination")
    p_invert.add_argument("--axis-order", default="auto",
                          choices=("auto", "rgb", "rbg", "grb", "gbr", "brg", "bgr"))
    p_invert.add_argument("--raw-method", default="demosaic",
                          choices=("demosaic", "cfa"),
                          help="RGB-light mono extraction (default: demosaic)")
    p_invert.add_argument("--input-space",
                          choices=("linear-rgb", "scanner-x5-rgb14"),
                          help="declared TIFF/DNG space; scanner-x5-rgb14 bypasses calibration")
    p_invert.add_argument(
        "--preview-x5-clear-base", nargs=3, type=float,
        metavar=("R14", "G14", "B14"),
        help="uncalibrated identity-density preview anchored to measured X5 base",
    )
    _camera_calibration_options(p_invert)
    p_invert.add_argument("--base-percentile", type=float, default=99.9,
                          help="uncalibrated-preview whole-frame film-base percentile")
    p_invert.add_argument(
        "--uncalibrated-preview", action="store_true",
        help="allow unmeasured whole-frame film-base estimation for a preview",
    )
    p_invert.add_argument("--gamma", type=float, default=2.0,
                          choices=(1.0, 1.8, 2.0, 2.1, 2.2, 2.4, 4.0),
                          help="native-proven FlexColor serializer Gamma")
    p_invert.add_argument("--rotate", type=int, default=0,
                          choices=(0, 90, 180, 270))

    p_patches = sub.add_parser(
        "calibrate-patches", help="fit camera to X5 and measure error on reserved patches",
    )
    p_patches.add_argument("manifest", help="JSON defining paired inputs, bases and patch locations")
    action = p_patches.add_mutually_exclusive_group()
    action.add_argument("-o", "--out", help="save a new calibration JSON after assessment")
    action.add_argument("--check", metavar="RIG_JSON",
                        help="score an existing calibration on a separate pair without fitting")

    p_calibrate = sub.add_parser(
        "calibrate-x5",
        help="fit a versioned camera-density to corrected-X5 calibration",
    )
    p_calibrate.add_argument("measurements", help="paired measurement JSON")
    p_calibrate.add_argument("-o", "--out", required=True,
                             help="version-4 X5 calibration JSON")

    p_icc = sub.add_parser("icc", help="summary of a shipped ICC profile")
    p_icc.add_argument("icc")
    p_icc.add_argument("--trc", metavar="TAG", default=None,
                       help="dump a TRC table (redTRC/greenTRC/blueTRC/grayTRC)")

    p_dec = sub.add_parser("decode",
        help="decode a 3F/FFF/3FR LogLuv raw to a normalized linear/gamma negative")
    p_dec.add_argument("image", help=".3fr / .fff raw file")
    p_dec.add_argument("-o", "--out", required=True,
                       help="output .tif (linear) or .png")
    p_dec.add_argument("--bits", type=int, default=16, choices=[8, 16])
    p_dec.add_argument("--gamma", type=float, default=1.0,
                       help="encode gamma (1.0=linear; 2.2=sRGB-ish)")
    p_dec.add_argument("--png", action="store_true", help="force 8-bit PNG out")
    p_dec.add_argument("--black", nargs=3, type=float, metavar=("R", "G", "B"),
                       help="per-channel black point in linear float")
    p_dec.add_argument("--white", nargs=3, type=float, metavar=("R", "G", "B"),
                       help="per-channel white point in linear float")
    p_dec.add_argument("--black-pct", type=float, default=0.2,
                       help="auto black percentile per channel")
    p_dec.add_argument("--white-pct", type=float, default=99.8,
                       help="auto white percentile per channel")
    p_dec.add_argument("--info", action="store_true",
                       help="decode + print stats but do not write")

    p_fff = sub.add_parser("fff",
        help="parse a scanner FFF file and optionally render it through the pipeline")
    p_fff.add_argument("fff", help="scanner .fff file (uncompressed RGB16)")
    p_fff.add_argument("-o", "--out", default=None,
                       help="output .tif (if omitted, prints info only)")
    p_fff.add_argument("--bits", type=int, default=8, choices=[8, 16],
                       help="8=exact B4C3 render; 16=raw active IFD0 source")
    p_fff.add_argument("--mosaic-out", default=None,
                       help="write the active B4C3 sample plane as a 16-bit TIFF")
    p_fff.add_argument("--x5-out", default=None,
                       help="write corrected-X5 RGB14 codes for alternate color processing")

    p_compare = sub.add_parser("compare",
        help="compare two images by decoded RGB8 pixels (zero tolerance)")
    p_compare.add_argument("actual")
    p_compare.add_argument("reference")

    args = ap.parse_args(argv)

    if args.cmd == "detect-film":
        from .auto_negative import detect_preview
        try:
            detect_preview(args.image)
        except (ValueError, OSError) as exc:
            sys.exit(f"cannot analyze scanner preview: {exc}")

    elif args.cmd == "auto-negative":
        from .auto_negative import run_auto_negative
        try:
            run_auto_negative(args)
        except (ValueError, OSError, ImportError, RuntimeError) as exc:
            sys.exit(f"cannot preview negative: {exc}")

    elif args.cmd == "profiles":
        from . import profiles
        root = Path(args.dir)
        files = sorted(root.glob("*.xml*"))
        if not files:
            sys.exit(f"no xml profiles in {root}")
        for f in files:
            d = profiles.load_profile(f)
            ic = profiles.image_setting(d)
            s = profiles.summarize(ic)
            print(f"- {profiles.strip_suffix(f.name)}")
            print(f"    FilmType={s['FilmType']} Mode={s['Mode']} "
                  f"Gamma={s['Gamma']} Contrast={s['Contrast']} "
                  f"Sat={s['Saturation']}")
            if args.expand:
                for gi, g in enumerate(profiles.gradations(ic)):
                    print(f"      grad{gi}: {g}")

    elif args.cmd == "lut":
        from . import lut
        d = lut.load_lut(args.lut_xml)
        print("matrices:")
        _p(lut.matrices(d))
        print("white pts:")
        _p(lut.white_points(d))
        print("clip:")
        _p(lut.clip(d))
        for k, v in lut.lut_tables(d).items():
            print(f"  {k}: {len(v)} floats, first={v[0]:.2f} last={v[-1]:.2f}")

    elif args.cmd == "profile":
        from . import profiles
        d = profiles.load_profile(args.profile)
        ic = profiles.image_setting(d)
        s = profiles.summarize(ic)
        for k, v in s.items():
            print(f"{k}: {v}")
        print("gradations:")
        for gi, g in enumerate(profiles.gradations(ic)):
            print(f"  grad{gi}: {g}")

    elif args.cmd == "apply":
        from . import profiles, curves
        from PIL import Image
        import numpy as np
        d = profiles.load_profile(args.profile)
        ic = profiles.image_setting(d)
        grad = profiles.gradations(ic)
        im = Image.open(args.image).convert("RGB")
        arr = np.asarray(im, dtype=np.float32) / 255.0
        out = curves.apply_gradations(arr, grad)
        Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(args.out)
        print(f"wrote {args.out}")

    elif args.cmd == "render":
        from . import render
        from PIL import Image
        import numpy as np
        im = Image.open(args.image).convert("RGB")
        arr = np.asarray(im, dtype=np.float32) / 255.0
        out = render.apply_profile(arr, args.profile, lut_path=args.lut)
        Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(args.out)
        print(f"wrote {args.out}")

    elif args.cmd == "invert":
        from .input_adapters import (
            dng_file_kind, load_dng_linear_raw, load_linear_tiff,
            load_raw_linear, load_rgb_light_stack,
        )
        from .inversion import load_x5_calibration, render_linear_rgb8
        from .scanner_render import c519_rgb_luts
        from PIL import Image
        import numpy as np

        if args.preview_x5_clear_base is not None and not all(
            0 <= value <= 16383 for value in args.preview_x5_clear_base
        ):
            sys.exit(
                "--preview-x5-clear-base requires three finite values in [0, 16383]"
            )
        if args.preview_x5_clear_base is not None and args.x5_calibration:
            sys.exit(
                "--preview-x5-clear-base cannot be combined with --x5-calibration"
            )
        if (
            args.preview_x5_clear_base is not None
            and args.input_space == "scanner-x5-rgb14"
        ):
            sys.exit("--preview-x5-clear-base applies only to camera/linear input")
        if (
            args.preview_x5_clear_base is not None
            and args.film_base is None
            and args.base_rect is None
        ):
            sys.exit(
                "--preview-x5-clear-base requires --film-base or --base-rect"
            )
        if args.x5_calibration and (
            args.rig_id is None or not args.rig_id.strip()
        ):
            sys.exit("--x5-calibration requires a nonempty --rig-id")
        if args.rig_id is not None and not args.x5_calibration:
            sys.exit("--rig-id requires --x5-calibration")
        if (
            args.linear_preprocessing_revision is not None
            and not args.x5_calibration
        ):
            sys.exit("--linear-preprocessing-revision requires --x5-calibration")
        if (
            args.x5_calibration
            and args.input_space != "scanner-x5-rgb14"
            and args.film_base is None
            and args.base_rect is None
        ):
            sys.exit("--x5-calibration requires --film-base or --base-rect")
        input_path = Path(args.inputs[0]) if len(args.inputs) == 1 else None
        dng_kind = None
        if (
            not args.rgb_lights
            and input_path is not None
            and input_path.suffix.lower() == ".dng"
        ):
            try:
                dng_kind = dng_file_kind(input_path)
            except ValueError as error:
                sys.exit(f"cannot invert input: {error}")
            if dng_kind == "unsupported":
                sys.exit(
                    "cannot invert input: genuine DNG contains no CFA or "
                    "LinearRaw raw IFD; RGB preview IFDs are not linear input"
                )
            if dng_kind in ("linear-raw", "cfa") and args.input_space is not None:
                sys.exit(
                    "--input-space cannot relabel a genuine camera-native DNG"
                )
        uses_linear_dng_adapter = dng_kind == "linear-raw"
        uses_linear_tiff_adapter = (
            not args.rgb_lights
            and input_path is not None
            and (
                input_path.suffix.lower() in (".tif", ".tiff")
                or (
                    input_path.suffix.lower() == ".dng"
                    and dng_kind == "tiff"
                    and args.input_space is not None
                )
            )
        )
        calibrated_revision_bound_input = (
            args.x5_calibration is not None
            and (
                (
                    uses_linear_tiff_adapter
                    and args.input_space == "linear-rgb"
                )
                or uses_linear_dng_adapter
            )
        )
        if (
            args.linear_preprocessing_revision is not None
            and not calibrated_revision_bound_input
        ):
            sys.exit(
                "--linear-preprocessing-revision applies only to calibrated "
                "linear-rgb TIFF/DNG or LinearRaw DNG input"
            )
        if calibrated_revision_bound_input and (
            args.linear_preprocessing_revision is None
            or not args.linear_preprocessing_revision.strip()
        ):
            sys.exit(
                "calibrated linear TIFF/LinearRaw DNG input requires a nonempty "
                "--linear-preprocessing-revision"
            )
        try:
            if args.rgb_lights:
                if len(args.inputs) != 3:
                    sys.exit("RGB-light inversion requires exactly three distinct RAW files")
                if args.input_space is not None:
                    sys.exit("--input-space applies only to a linear TIFF/DNG")
                source = load_rgb_light_stack(
                    args.inputs, axis_order=args.axis_order, method=args.raw_method,
                )
            elif len(args.inputs) == 1:
                path = input_path
                if uses_linear_tiff_adapter:
                    if args.input_space is None:
                        sys.exit(
                            "TIFF input requires --input-space linear-rgb or "
                            "scanner-x5-rgb14"
                        )
                    source = load_linear_tiff(
                        path,
                        space=args.input_space,
                        upstream_preprocessing_revision=args.linear_preprocessing_revision,
                    )
                elif uses_linear_dng_adapter:
                    source = load_dng_linear_raw(
                        path,
                        upstream_preprocessing_revision=(
                            args.linear_preprocessing_revision
                        ),
                    )
                elif path.suffix.lower() in (".arw", ".dng", ".3fr", ".raw"):
                    if args.input_space is not None:
                        sys.exit("--input-space applies only to a linear TIFF/DNG")
                    source = load_raw_linear(path)
                else:
                    sys.exit("invert accepts a linear TIFF, ARW/DNG/RAW, or three RGB-light RAWs")
            else:
                sys.exit("three-file RGB-light inversion requires --rgb-lights")
            if (
                source.space != "scanner-x5-rgb14"
                and args.film_base is None
                and args.base_rect is None
                and not args.uncalibrated_preview
            ):
                raise ValueError(
                    "camera/linear input requires --film-base, --base-rect, or "
                    "--uncalibrated-preview"
                )
            calibration = (
                load_x5_calibration(args.x5_calibration)
                if args.x5_calibration else None
            )
            pixels, film_base = render_linear_rgb8(
                source,
                c519_rgb_luts(args.gamma, 1),
                film_base=args.film_base,
                film_base_rect=(tuple(args.base_rect) if args.base_rect else None),
                film_base_percentile=args.base_percentile,
                x5_calibration=calibration,
                preview_x5_clear_base=args.preview_x5_clear_base,
                rig_id=args.rig_id,
                allow_uncalibrated_preview=args.uncalibrated_preview,
            )
        except ValueError as error:
            sys.exit(f"cannot invert input: {error}")
        if args.rotate:
            pixels = np.rot90(pixels, args.rotate // 90)
        Image.fromarray(pixels).save(args.out)
        if args.preview_x5_clear_base is not None:
            output_kind = "uncalibrated base-anchored X5 preview RGB8"
        elif source.space != "scanner-x5-rgb14" and calibration is None:
            output_kind = "uncalibrated FlexColor-tail preview RGB8"
        else:
            output_kind = "FlexColor-tail RGB8"
        print(f"wrote {args.out} ({pixels.shape[1]}x{pixels.shape[0]}, {output_kind})")
        print("input space:", source.space)
        if film_base is not None:
            print("film base:", [round(float(value), 7) for value in film_base])
        if source.space == "scanner-x5-rgb14":
            print("X5 boundary: already-corrected input")
        elif calibration is not None:
            print(
                f"X5 calibration: {args.x5_calibration} "
                f"(schema version {calibration.version})"
            )
            print(f"rig ID: {calibration.rig_id}")
        elif args.preview_x5_clear_base is not None:
            print("uncalibrated base-anchored preview: identity density mapping")
            print("preview X5 clear base RGB14:", args.preview_x5_clear_base)
            print("calibrated color still requires paired rank-3 camera/X5 samples")
        else:
            print("uncalibrated preview: no camera-to-X5 transform")
        assignment = source.metadata.get("axis_assignment")
        if assignment:
            print("RGB lights:", assignment)

    elif args.cmd == "calibrate-patches":
        import json
        from .paired_patches import run_paired_patches
        try:
            report = run_paired_patches(args.manifest, args.out, check=args.check)
        except (ValueError, OSError, ImportError, RuntimeError) as exc:
            sys.exit(f"cannot calibrate patches: {exc}")
        print(json.dumps(report, indent=2, allow_nan=False))

    elif args.cmd == "calibrate-x5":
        from .inversion import fit_x5_calibration_file, save_x5_calibration

        try:
            fit = fit_x5_calibration_file(args.measurements)
            save_x5_calibration(args.out, fit.calibration)
        except ValueError as error:
            sys.exit(f"cannot calibrate X5: {error}")
        print(
            f"wrote {args.out} "
            f"(X5 calibration schema version {fit.calibration.version})"
        )
        print(f"rig ID: {fit.calibration.rig_id}")
        print(f"paired samples: {fit.sample_count}")
        print(f"density RMSE: {fit.density_rmse:.12g}")
        print(f"density max abs error: {fit.density_max_abs_error:.12g}")

    elif args.cmd == "icc":
        from . import icc as iccmod
        p = iccmod.ICC(args.icc)
        s = p.summary()
        print(f"file       : {s['file']}")
        print(f"version    : ICC v{s['version']}")
        print(f"class      : {s['class']}   space: {s['space']} -> {s['pcs']}")
        print(f"description: {s['description']}")
        print(f"tags       : {sorted(p.tags)}")
        if p.rgb_to_xyz() is not None:
            print("colorants  :")
            for row in p.rgb_to_xyz():
                print(f"    ({row[0]:.5f}, {row[1]:.5f}, {row[2]:.5f})")
        if args.trc:
            t = p.trc_table(args.trc)
            if t is None:
                print(f"{args.trc}: identity")
            else:
                print(f"{args.trc}: {len(t)} pts  "
                      f"min={min(t):.5f} max={max(t):.5f}")
                print("    ", [round(v, 4) for v in t[::max(1, len(t) // 16)]])

    elif args.cmd == "decode":
        from . import threef
        import numpy as np
        black = args.black and tuple(args.black)
        white = args.white and tuple(args.white)
        if args.info:
            r = threef.load_3f(args.image)
            lin = r["linear_rgb"]
            lo = black or np.percentile(lin.reshape(-1, 3), args.black_pct, axis=0)
            hi = white or np.percentile(lin.reshape(-1, 3), args.white_pct, axis=0)
            print("size:", r["width"], "x", r["height"])
            print("photometric:", r["photometric"],
                  "compression:", r["compression"])
            print("linear dtype:", lin.dtype, "min/max:",
                  round(float(lin.min()), 3), round(float(lin.max()), 3))
            print("auto black:", [round(x, 4) for x in lo])
            print("auto white:", [round(x, 4) for x in hi])
            return 0
        stats = threef.convert(
            args.image, args.out, gamma=args.gamma,
            black=black, white=white,
            black_pct=args.black_pct, white_pct=args.white_pct,
            bits=args.bits, png=(args.png or args.bits == 8))
        print(f"decoded {args.image} -> {args.out} "
              f"({stats['size'][0]}x{stats['size'][1]})")
        print("black:", [round(x, 4) for x in stats["black"]],
              "white:", [round(x, 4) for x in stats["white"]],
              "gamma:", stats["enc_gamma"])

    elif args.cmd == "fff":
        from . import scanner_fff
        import numpy as np
        try:
            fff = scanner_fff.read_scanner_fff(
                args.fff, load_ifd0_pixels=(args.bits == 16),
            )
        except scanner_fff.UnsupportedFFF as e:
            sys.exit(f"not a scanner FFF: {e}")
        s = fff.summary()
        print(f"file       : {s['path']}")
        print(f"dimensions : {s['width']} x {s['height']}")
        print(f"pixel range: {s['pixel_range']}")
        print(f"IFDs       : {s['n_ifds']}")
        if s["acquisition_ppi"]:
            print(f"acq ppi    : {s['acquisition_ppi']}")
        if s["software"]:
            print(f"software   : {s['software']}")
        if s["has_settings"]:
            print(f"settings   : {s['n_settings_records']} records, "
                  f"selected #{s['current_ix']}")
            fs = s.get("film_settings")
            if fs:
                print(f"  FilmType={fs.get('FilmType')} "
                      f"FilmCurve={fs.get('FilmCurve')} "
                      f"Gamma={fs.get('Gamma')} Mode={fs.get('Mode')}")
            icc = s.get("icc_profiles")
            if icc:
                print(f"  InputProfile: {icc.get('InputProfile')}")
                print(f"  RGBProfile:   {icc.get('RGBProfile')}")
        else:
            print("settings   : (none / not parseable)")
        if s["has_thumbnail"]:
            print("thumbnail  : present")
        if s["has_legacy_settings"]:
            print("legacy     : B4C5 present")
        if s["has_mosaic"]:
            width, height = s["active_mosaic_size"]
            print(f"B4C3 raw   : present ({width}x{height} active)")

        if args.mosaic_out:
            if fff.active_mosaic_u16 is None:
                sys.exit("FFF has no valid B4C3 mosaic")
            try:
                import tifffile
            except ImportError:
                sys.exit("16-bit TIFF output needs `tifffile` (pip install tifffile)")
            tifffile.imwrite(args.mosaic_out, fff.active_mosaic_u16,
                             photometric="minisblack", metadata=None)
            print(f"wrote {args.mosaic_out} (active B4C3, 16-bit)")

        scanner_mosaic_stream = None
        streaming_size = False
        active_mosaic_size = s.get("active_mosaic_size")
        if fff.has_b4c3_tag and active_mosaic_size is not None:
            from . import scanner_mosaic_stream
            streaming_size = (
                tuple(active_mosaic_size)
                in scanner_mosaic_stream.PROVEN_STREAMING_SIZES
            )

        streamed_both = False
        if (
            streaming_size
            and args.x5_out
            and args.out
            and args.bits == 8
        ):
            try:
                scanner_mosaic_stream.write_x5_rgb14_and_rgb8(
                    fff, args.x5_out, args.out,
                )
            except scanner_fff.UnsupportedFFF as e:
                sys.exit(f"unsupported exact scanner render: {e}")
            except (ImportError, ValueError) as e:
                sys.exit(f"cannot write exact scanner outputs: {e}")
            width, height = active_mosaic_size
            print(
                f"wrote {args.x5_out} "
                f"({width}x{height}, corrected-X5 RGB14 codes)"
            )
            streamed_both = True

        if args.x5_out and not streamed_both:
            if fff.has_b4c3_tag:
                if streaming_size:
                    try:
                        scanner_mosaic_stream.write_x5_rgb14(fff, args.x5_out)
                    except scanner_fff.UnsupportedFFF as e:
                        sys.exit(f"unsupported corrected-X5 scanner export: {e}")
                    except ImportError as e:
                        sys.exit(f"cannot write corrected-X5 scanner export: {e}")
                    width, height = active_mosaic_size
                else:
                    from . import scanner_render
                    try:
                        pixels = scanner_render.render_x5_rgb14(fff)
                    except scanner_fff.UnsupportedFFF as e:
                        sys.exit(f"unsupported corrected-X5 scanner export: {e}")
                    try:
                        import tifffile
                    except ImportError:
                        sys.exit("corrected-X5 TIFF output needs `tifffile`")
                    tifffile.imwrite(
                        args.x5_out, pixels, photometric="rgb", metadata=None,
                    )
                    height, width = pixels.shape[:2]
            else:
                from . import scanner_direct
                try:
                    scanner_direct.write_x5_rgb14(fff, args.x5_out)
                except scanner_fff.UnsupportedFFF as e:
                    sys.exit(f"unsupported corrected-X5 scanner export: {e}")
                width, height = fff.width, fff.height
            print(
                f"wrote {args.x5_out} ({width}x{height}, corrected-X5 RGB14 codes)"
            )

        if args.out:
            if args.bits == 8:
                if fff.has_b4c3_tag:
                    if streamed_both:
                        width, height = active_mosaic_size
                    elif streaming_size:
                        try:
                            scanner_mosaic_stream.write_rgb8(fff, args.out)
                        except scanner_fff.UnsupportedFFF as e:
                            sys.exit(f"unsupported exact scanner render: {e}")
                        except ImportError as e:
                            sys.exit(f"cannot write exact scanner render: {e}")
                        width, height = active_mosaic_size
                    else:
                        from . import scanner_render
                        from PIL import Image
                        try:
                            pixels = scanner_render.render_rgb8(fff)
                        except scanner_fff.UnsupportedFFF as e:
                            sys.exit(f"unsupported exact scanner render: {e}")
                        Image.fromarray(pixels).save(args.out)
                        height, width = pixels.shape[:2]
                else:
                    from . import scanner_direct
                    try:
                        output_size = scanner_direct.write_rgb8(fff, args.out)
                    except scanner_fff.UnsupportedFFF as e:
                        sys.exit(f"unsupported exact scanner render: {e}")
                    width, height = (
                        (fff.width, fff.height)
                        if output_size is None else output_size
                    )
                label = "exact FlexColor RGB8"
            else:
                # This is an explicit source export, not a rendered image.
                if fff.active_pixels_u14 is None:
                    sys.exit("IFD0 dimensions do not match the B4C7 crop geometry")
                try:
                    import tifffile
                except ImportError:
                    sys.exit("16-bit TIFF output needs `tifffile` (pip install tifffile)")
                pixels = fff.active_pixels_u14.astype(np.uint16)
                tifffile.imwrite(args.out, pixels, photometric="rgb")
                label = "16-bit raw IFD0 source"
                height, width = pixels.shape[:2]
            print(f"wrote {args.out} ({width}x{height}, {label})")

    elif args.cmd == "compare":
        import numpy as np
        actual, actual_shift, actual_gray = _decoded_rgb8_source(args.actual)
        reference, reference_shift, reference_gray = _decoded_rgb8_source(
            args.reference
        )
        actual_shape = actual.shape + ((3,) if actual_gray else ())
        reference_shape = reference.shape + ((3,) if reference_gray else ())
        if actual_shape != reference_shape:
            print(f"exact: no (dimensions {actual_shape[1]}x{actual_shape[0]} != "
                  f"{reference_shape[1]}x{reference_shape[0]})")
            return 1
        differing = 0
        maximum = 0
        for row in range(0, actual.shape[0], 64):
            stop = min(row + 64, actual.shape[0])
            actual_block = np.asarray(actual[row:stop])
            reference_block = np.asarray(reference[row:stop])
            if actual_shift:
                actual_block = (actual_block >> actual_shift).astype(np.uint8)
            if reference_shift:
                reference_block = (reference_block >> reference_shift).astype(np.uint8)
            if actual_gray:
                actual_block = np.repeat(actual_block[..., None], 3, axis=2)
            if reference_gray:
                reference_block = np.repeat(reference_block[..., None], 3, axis=2)
            delta = np.abs(
                actual_block.astype(np.int16)
                - reference_block.astype(np.int16)
            )
            differing += int(np.count_nonzero(delta))
            if delta.size:
                maximum = max(maximum, int(delta.max()))
        component_count = int(np.prod(actual_shape))
        print(f"exact: {'yes' if differing == 0 else 'no'}")
        print(f"differing components: {differing}/{component_count}")
        print(f"maximum delta: {maximum}")
        return int(differing != 0)
    return 0


def _p(d):
    for k, v in d.items():
        if isinstance(v, list) and v and isinstance(v[0], list):
            print(f"  {k}: {len(v)}x{len(v[0])} first={v[0]}")
        else:
            print(f"  {k}: {v}")


def _decoded_rgb8_source(path):
    """Return pixels, high-bit shift, and whether gray must expand to RGB."""
    import numpy as np

    try:
        import tifffile
        pixels = tifffile.memmap(path)
        if pixels.ndim == 2 and pixels.dtype.kind == "u":
            if pixels.dtype.itemsize == 1:
                return pixels, 0, True
            if pixels.dtype.itemsize == 2:
                return pixels, 8, True
        if pixels.ndim == 3 and pixels.shape[2] == 3:
            if pixels.dtype.kind == "u" and pixels.dtype.itemsize == 1:
                return pixels, 0, False
            if pixels.dtype.kind == "u" and pixels.dtype.itemsize == 2:
                return pixels, 8, False
    except (ImportError, IndexError, OSError, TypeError, ValueError):
        pass

    from PIL import Image
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB")).copy(), 0, False
