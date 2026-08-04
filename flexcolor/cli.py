"""CLI for flexcolor: summarize profiles and apply a film curve to an image."""
import argparse
from pathlib import Path
import sys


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

    args = ap.parse_args(argv)

    if args.cmd == "profiles":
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
        print("matrices:"); _p(lut.matrices(d))
        print("white pts:"); _p(lut.white_points(d))
        print("clip:"); _p(lut.clip(d))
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
    return 0


def _p(d):
    for k, v in d.items():
        if isinstance(v, list) and v and isinstance(v[0], list):
            print(f"  {k}: {len(v)}x{len(v[0])} first={v[0]}")
        else:
            print(f"  {k}: {v}")
