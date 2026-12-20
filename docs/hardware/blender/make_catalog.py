"""Catalog of the hardware media for the web: what exists on disk, with sizes, posters and light previews.

Usage (from docs/hardware):  python blender/make_catalog.py
Needs ffprobe, ffmpeg and ImageMagick (magick) in PATH. Writes web/catalog.json, web/posters/*.webp (one frame per
video) and web/stills/*.webp (photos scaled for the page). Paths in the catalog are relative to docs/hardware, so the
same file works from a local folder or from any static host that mirrors that folder.
"""

import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from smartpot_hw import spec  # noqa: E402

POSTER_WIDTH = {"desktop": 960, "mobile": 540}
STILL_WIDTH = 1280
VIDEO = re.compile(
    r"^SmartPot_(?P<code>SP-[A-Z]+)_(?:(?P<crop>[A-Z]+)_)?(?P<kind>ad|assembly|turntable)"
    r"(?:_(?P<fmt>desktop|mobile))?(?:_(?P<lang>es|en))?\.mp4$"
)
# Foto de catálogo, encuadre por formato de pantalla (_desktop, _mobile) o detalle (_detail_<pieza>).
STILL = re.compile(
    r"^(?P<code>SP-[A-Z]+)_(?P<crop>[A-Z]+)(?:_(?P<format>desktop|mobile))?(?:_detail_(?P<detail>[a-z]+))?\.jpg$"
)
# Momento del video que sirve de póster: el producto entero, no un fundido ni un rótulo.
POSTER_AT = {"ad": 0.07, "assembly": 0.97, "turntable": 0.0}


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def image_size(path):
    out = subprocess.run(["magick", "identify", "-format", "%w %h", path + "[0]"], capture_output=True, text=True)
    w, h = out.stdout.split()
    return [int(w), int(h)]


def probe(path):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(out.stdout)
    stream = data["streams"][0]
    return [stream["width"], stream["height"]], round(float(data["format"]["duration"]), 2)


def fresh(target, source):
    """El derivado existe y es más nuevo que su origen."""
    return os.path.exists(target) and os.path.getmtime(target) >= os.path.getmtime(source)


def poster(path, kind, fmt, duration):
    out = os.path.join(ROOT, "web", "posters", os.path.basename(path)[:-4] + ".webp")
    if not fresh(out, path):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        at = max(0.0, min(duration - 0.1, duration * POSTER_AT[kind]))
        png = out[:-5] + ".png"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", "{:.2f}".format(at), "-i", path, "-frames:v", "1", png], check=True
        )
        w = POSTER_WIDTH[fmt]
        subprocess.run(["magick", png, "-resize", "{}x".format(w), "-quality", "72", out], check=True)
        os.remove(png)
    return rel(out)


def still(path):
    out = os.path.join(ROOT, "web", "stills", os.path.basename(path)[:-4] + ".webp")
    if not fresh(out, path):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        subprocess.run(
            ["magick", path, "-resize", "{}x>".format(STILL_WIDTH), "-quality", "74", "-define", "webp:method=6", out],
            check=True,
        )
    return {"file": rel(out), "size": image_size(out), "original": rel(path), "originalSize": image_size(path)}


def videos(code):
    found = {}
    folder = os.path.join(ROOT, "videos")
    for name in sorted(os.listdir(folder)):
        m = VIDEO.match(name)
        if not m or m["code"] != code:
            continue
        path = os.path.join(folder, name)
        size, duration = probe(path)
        fmt = m["fmt"] or ("mobile" if size[1] > size[0] else "desktop")
        key = (m["kind"], fmt, m["lang"], m["crop"])
        item = {
            "kind": m["kind"],
            "format": fmt,
            "lang": m["lang"],
            "crop": m["crop"],
            "file": rel(path),
            "size": size,
            "duration": duration,
            "_named": m["fmt"] is not None,
        }
        # Mientras convivan los nombres viejos (sin formato) y los nuevos, gana el nuevo.
        if key in found and found[key]["_named"] and not item["_named"]:
            continue
        found[key] = item
    items = sorted(found.values(), key=lambda v: (v["kind"], v["format"], v["lang"] or "", v["crop"] or ""))
    for item in items:
        del item["_named"]
        item["poster"] = poster(os.path.join(ROOT, item["file"]), item["kind"], item["format"], item["duration"])
    return items


def plan(code):
    folder = os.path.join(ROOT, "plans")
    for name in sorted(os.listdir(folder)):
        if name.endswith("_{}.pdf".format(code)):
            stem = name[:-4]
            pages = []
            for page in sorted(os.listdir(folder)):
                if page.startswith(stem + "_p") and page.endswith(".webp"):
                    full = os.path.join(folder, page)
                    pages.append({"file": rel(full), "size": image_size(full)})
            return {"sheet": stem.split("_")[0], "pdf": rel(os.path.join(folder, name)), "pages": pages}
    return None


def stills(code):
    folder = os.path.join(ROOT, "renders")
    items = []
    for name in sorted(os.listdir(folder)):
        m = STILL.match(name)
        if m and m["code"] == code:
            items.append(
                {"crop": m["crop"], "detail": m["detail"], "format": m["format"], **still(os.path.join(folder, name))}
            )
    return items


def spins(code):
    folder = os.path.join(ROOT, "web", code, "spin")
    out = {}
    if os.path.isdir(folder):
        for crop in sorted(os.listdir(folder)):
            frames = sorted(n for n in os.listdir(os.path.join(folder, crop)) if n.endswith(".webp"))
            if frames:
                first = os.path.join(folder, crop, frames[0])
                out[crop.upper()] = {
                    "dir": rel(os.path.join(folder, crop)),
                    "count": len(frames),
                    "size": image_size(first),
                }
    return out


def optional(path):
    return rel(path) if os.path.exists(path) else None


def main():
    systems = []
    for key, system in spec.SYSTEMS.items():
        code = system["code"]
        web = os.path.join(ROOT, "web", code)
        with open(os.path.join(web, "manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        scroll = {}
        for fmt in POSTER_WIDTH:
            path = os.path.join(web, "scroll_{}.json".format(fmt))
            if os.path.exists(path):
                scroll[fmt] = rel(path)
        systems.append(
            {
                "code": code,
                "key": key,
                "form": system["form"],
                "name": system["name"],
                "crops": manifest["crops"],
                "manifest": rel(os.path.join(web, "manifest.json")),
                "modes": optional(os.path.join(web, "modes.json")),
                "scroll": scroll,
                "spin": spins(code),
                "videos": videos(code),
                "plan": plan(code),
                "stills": stills(code),
            }
        )
        print("CATALOG", code, len(systems[-1]["videos"]), "videos", len(systems[-1]["stills"]), "stills", flush=True)
    control = [s for s in os.listdir(os.path.join(ROOT, "renders")) if s.startswith("SP-CTL_")]
    lineup = os.path.join(ROOT, "renders", "SmartPot_lineup.jpg")
    data = {
        "version": 1,
        "generated": datetime.date.today().isoformat(),
        "systems": systems,
        "control": {
            "code": "SP-CTL",
            "plan": plan("SP-CTL"),
            "stills": [
                {"view": name[7:-4], **still(os.path.join(ROOT, "renders", name))}
                for name in sorted(control)
                if name.endswith(".jpg")
            ],
        },
        "lineup": still(lineup) if os.path.exists(lineup) else None,
    }
    with open(os.path.join(ROOT, "web", "catalog.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


if __name__ == "__main__":
    main()
