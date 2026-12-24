"""Frame sequences for the scroll-driven story on the web, taken from the rendered commercial frames.

Usage (from docs/hardware):  python blender/make_scroll.py pot:desktop nft:mobile [--source ad|film]   (or --all)
                             python blender/make_scroll.py pot nft --plan    frame plan of the film, reads no frames
Needs ImageMagick (magick) in PATH and the frames of each commercial:
  ad    build/frames/<code>_ad_<format>, written to web/<code>/scroll/<format> and web/<code>/scroll_<format>.json
  film  build/bob/frames/<shot>_<format>, written to web/<code>/scroll/film_<format> and scroll_film_<format>.json
Both can live side by side: make_catalog.py prefers the film sequence of a system as soon as it exists.

The film sequence takes about 180 frames, shared among the shots in proportion to their length and taken from the
part of each shot that the commercial shows without a dissolve; its chapters follow the acts of shots.py.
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
sys.path.insert(0, os.path.join(ROOT, "bob", "tools"))

from bobkit import duration, frames_dir  # noqa: E402
from shots import FADE, FPS, GROW, SHOTS, act_of, sequence  # noqa: E402

from smartpot_hw import spec  # noqa: E402

COUNT = 160
QUALITY = 66
SIZES = {"desktop": (1280, 720), "mobile": (720, 1280)}
FILM_COUNT = 180  # cuadros de la secuencia del comercial extendido, repartidos según la duración de cada toma
# Capítulo de la web para cada acto de shots.py (los nombres que ya traduce la página).
ACT_CHAPTERS = {
    "open": "hero",
    "sense": "sensors",
    "decide": "silicon",
    "water": "actuators",
    "air": "actuators",
    "grow": "growth",
    "close": "reassembly",
}
CHAPTERS = ("hero", "sensors", "silicon", "data", "actuators", "growth", "reassembly")


def _index(frame, picks):
    """Posición de la secuencia más cercana a un cuadro del comercial."""
    return min(range(len(picks)), key=lambda i: abs(picks[i] - frame))


def write_frames(out, sources, fmt, quality):
    """Convierte los cuadros a WebP numerados; borra antes los de una versión anterior."""
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        if name.endswith(".webp"):
            os.remove(os.path.join(out, name))
    w, h = SIZES[fmt]

    def encode(item):
        i, source = item
        target = os.path.join(out, "{:03d}.webp".format(i))
        cmd = ["magick", source, "-resize", "{}x{}".format(w, h), "-quality", str(quality)]
        subprocess.run([*cmd, "-define", "webp:method=6", target], check=True)

    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) - 2)) as pool:
        list(pool.map(encode, enumerate(sources)))


def save(code, fmt, name, folder, frames, chapters, acts):
    """JSON de la secuencia, con el mismo esquema para las dos fuentes."""
    data = {
        "code": code,
        "format": fmt,
        "count": len(frames),
        "size": list(SIZES[fmt]),
        "frames": [{"file": "scroll/{}/{:03d}.webp".format(folder, i), "source": f} for i, f in enumerate(frames)],
        "chapters": chapters,
        "acts": acts,
    }
    with open(os.path.join(ROOT, "web", code, name), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    out = os.path.join(ROOT, "web", code, "scroll", folder)
    size = sum(os.path.getsize(os.path.join(out, n)) for n in os.listdir(out))
    print("SCROLL", code, folder, len(frames), "frames", "{:.1f} MB".format(size / 1e6), flush=True)


def shares(lengths, count):
    """Reparte count cuadros según las duraciones (restos mayores), con al menos 4 por toma."""
    raw = [count * d / sum(lengths) for d in lengths]
    out = [max(4, int(r)) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - int(raw[i]), reverse=True):
        if sum(out) >= count:
            break
        out[i] += 1
    return out


def film_plan(key, count=FILM_COUNT):
    """Cuadros, capítulos y rótulos del comercial extendido: [(toma, cuadro)], capítulos y actos."""
    shots = sequence(key)
    picks, chapters, acts = [], [], []
    for shot, n in zip(shots, shares([duration(s) for s in shots], count), strict=True):
        total = round(duration(shot) * FPS)
        # Solo la parte que el comercial muestra sin fundido: de FADE al final menos FADE.
        first, last = FADE * FPS + 1, total - FADE * FPS
        start = len(picks)
        picks += [(shot, round(first + (last - first) * i / (n - 1))) for i in range(n)]
        act = act_of(shot)
        if not chapters or chapters[-1]["id"] != ACT_CHAPTERS[act]:
            chapters.append({"id": ACT_CHAPTERS[act], "from": start})
        if act == "close":
            continue
        if act == "open":
            name = spec.SYSTEMS[key]["name"]
            texts = {lang: {"title": "SmartPot", "text": name[lang]} for lang in GROW}
        elif act == "grow":
            texts = {lang: {"title": GROW[lang][0], "text": GROW[lang][1]} for lang in GROW}
        else:
            texts = {lang: {"title": SHOTS[shot]["title"][lang], "text": SHOTS[shot]["text"][lang]} for lang in GROW}
        acts.append({"from": start + 1, "to": start + n - 2, **texts})
    return picks, chapters, acts


def print_plan(key):
    """Plan completo sin leer cuadros: tomas con sus cuadros, capítulos y tramos de rótulo."""
    picks, chapters, acts = film_plan(key)
    shots = {}
    for shot, frame in picks:
        shots.setdefault(shot, []).append(frame)
    data = {
        "system": key,
        "count": len(picks),
        "shots": [{"shot": s, "seconds": duration(s), "frames": f} for s, f in shots.items()],
        "chapters": chapters,
        "acts": [{"from": a["from"], "to": a["to"], "title": a["en"]["title"]} for a in acts],
    }
    print(json.dumps(data, ensure_ascii=False))


def make_film_scroll(key, fmt, quality=QUALITY):
    """Historia por scroll a partir de los cuadros limpios de las tomas de Bob."""
    picks, chapters, acts = film_plan(key)
    sources = [os.path.join(frames_dir(shot, fmt), "f_{:04d}.png".format(frame)) for shot, frame in picks]
    missing = sorted({shot for (shot, _), path in zip(picks, sources, strict=True) if not os.path.exists(path)})
    if missing:
        raise SystemExit("missing frames of {} {}: {}".format(key, fmt, " ".join(missing)))
    code, folder = spec.SYSTEMS[key]["code"], "film_" + fmt
    write_frames(os.path.join(ROOT, "web", code, "scroll", folder), sources, fmt, quality)
    save(code, fmt, "scroll_film_{}.json".format(fmt), folder, [f for _, f in picks], chapters, acts)


def make(key, fmt, count=COUNT, quality=QUALITY):
    code = spec.SYSTEMS[key]["code"]
    src = os.path.join(ROOT, "build", "frames", "{}_ad_{}".format(code, fmt))
    end = spec.AD_ACTS[-1]
    if not os.path.exists(os.path.join(src, "f_{:04d}.png".format(end))):
        raise SystemExit("missing frames of {} {}: render the commercial first".format(code, fmt))
    # Cuadros repartidos en toda la historia; el último es el sistema armado del cierre.
    picks = [round(1 + (end - 1) * i / (count - 1)) for i in range(count)]
    sources = [os.path.join(src, "f_{:04d}.png".format(frame)) for frame in picks]
    write_frames(os.path.join(ROOT, "web", code, "scroll", fmt), sources, fmt, quality)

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
    save(code, fmt, "scroll_{}.json".format(fmt), fmt, picks, chapters, acts)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("jobs", nargs="*", help="key:format, e.g. pot:desktop")
    ap.add_argument("--all", action="store_true", help="Every system and format whose frames are complete")
    ap.add_argument("--count", type=int, default=COUNT, help="Frames of an ad sequence")
    ap.add_argument("--source", choices=("ad", "film"), default="ad")
    ap.add_argument("--list", action="store_true", help="Print a summary of the film plan and write nothing")
    ap.add_argument("--plan", action="store_true", help="Print the full film plan (frames per shot) and write nothing")
    args = ap.parse_args()
    jobs = [(j.split(":") + ["desktop"])[:2] for j in args.jobs]
    if args.plan:
        for key in dict.fromkeys(k for k, _ in jobs) or spec.SYSTEMS:
            print_plan(key)
        return
    if args.all:
        jobs = [(k, f) for f in SIZES for k in spec.SYSTEMS]
    for key, fmt in jobs:
        try:
            if args.list:
                picks, chapters, acts = film_plan(key)
                print(json.dumps({"count": len(picks), "chapters": chapters, "acts": len(acts)}))
            elif args.source == "film":
                make_film_scroll(key, fmt)
            else:
                make(key, fmt, args.count)
        except SystemExit as exc:
            if not args.all:
                raise
            print("skip", key, fmt, "-", exc, flush=True)


if __name__ == "__main__":
    main()
