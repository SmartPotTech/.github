"""Frame sequences for the scroll-driven story on the web, taken from the rendered commercial frames.

Usage (from docs/hardware):  python blender/make_scroll.py pot:desktop nft:mobile   (or --all)
Needs the frames of each commercial in build/frames/<code>_ad_<format> and ImageMagick (magick) in PATH.
Writes web/<code>/scroll/<format>/NNN.webp and web/<code>/scroll_<format>.json with the chapters and their texts.
"""

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from smartpot_hw import spec  # noqa: E402

COUNT = 160
QUALITY = 66
SIZES = {"desktop": (1280, 720), "mobile": (720, 1280)}
CHAPTERS = ("hero", "sensors", "silicon", "data", "actuators", "growth", "reassembly")


def _index(frame, picks):
    """Posición de la secuencia más cercana a un cuadro del comercial."""
    return min(range(len(picks)), key=lambda i: abs(picks[i] - frame))


def make(key, fmt, count=COUNT, quality=QUALITY):
    code = spec.SYSTEMS[key]["code"]
    src = os.path.join(ROOT, "build", "frames", "{}_ad_{}".format(code, fmt))
    end = spec.AD_ACTS[-1]
    if not os.path.exists(os.path.join(src, "f_{:04d}.png".format(end))):
        raise SystemExit("missing frames of {} {}: render the commercial first".format(code, fmt))
    # Cuadros repartidos en toda la historia; el último es el sistema armado del cierre.
    picks = [round(1 + (end - 1) * i / (count - 1)) for i in range(count)]
    out = os.path.join(ROOT, "web", code, "scroll", fmt)
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        if name.endswith(".webp"):
            os.remove(os.path.join(out, name))
    w, h = SIZES[fmt]

    def encode(item):
        i, frame = item
        cmd = [
            "magick",
            os.path.join(src, "f_{:04d}.png".format(frame)),
            "-resize",
            "{}x{}".format(w, h),
            "-quality",
            str(quality),
            "-define",
            "webp:method=6",
            os.path.join(out, "{:03d}.webp".format(i)),
        ]
        subprocess.run(cmd, check=True)

    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) - 2)) as pool:
        list(pool.map(encode, enumerate(picks)))

    fps = spec.AD_FPS
    acts = []
    for a, b, texts, *_place in spec.ad_captions(key)[:-1]:
        acts.append(
            {
                "from": _index(a * fps + 1, picks),
                "to": _index(b * fps + 1, picks),
                "es": {"title": texts["es"][0], "text": texts["es"][1]},
                "en": {"title": texts["en"][0], "text": texts["en"][1]},
            }
        )
    chapters = [{"id": cid, "from": _index(f, picks)} for cid, f in zip(CHAPTERS, spec.AD_ACTS, strict=False)]
    data = {
        "code": code,
        "format": fmt,
        "count": count,
        "size": [w, h],
        "frames": [{"file": "scroll/{}/{:03d}.webp".format(fmt, i), "source": f} for i, f in enumerate(picks)],
        "chapters": chapters,
        "acts": acts,
    }
    with open(os.path.join(ROOT, "web", code, "scroll_{}.json".format(fmt)), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    size = sum(os.path.getsize(os.path.join(out, n)) for n in os.listdir(out))
    print("SCROLL", code, fmt, count, "frames", "{:.1f} MB".format(size / 1e6), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("jobs", nargs="*", help="key:format, e.g. pot:desktop")
    ap.add_argument("--all", action="store_true", help="Every system and format whose frames are complete")
    ap.add_argument("--count", type=int, default=COUNT)
    args = ap.parse_args()
    jobs = [j.split(":") for j in args.jobs]
    if args.all:
        jobs = [(k, f) for f in SIZES for k in spec.SYSTEMS]
    for key, fmt in jobs:
        try:
            make(key, fmt, args.count)
        except SystemExit as exc:
            if not args.all:
                raise
            print("skip", key, fmt, "-", exc, flush=True)


if __name__ == "__main__":
    main()
