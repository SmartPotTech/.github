"""Catalog of the hardware media for the web: what exists on disk, with sizes, posters and light previews.

Usage (from docs/hardware):  python blender/make_catalog.py
Needs ffprobe, ffmpeg and ImageMagick (magick) in PATH. Writes web/catalog.json, web/posters/*.webp (one frame per
video) and web/stills/*.webp (photos scaled for the page). Paths in the catalog are relative to docs/hardware, so the
same file works from a local folder or from any static host that mirrors that folder.

The macro shots and extended commercials come from bob/ (see bob/tools/shots.py). Whatever is not rendered yet is left
out, so the page never points to a missing file:
  macros   root list in the order of the film acts; each item has id, kind (sensor, controller or actuator), channel,
           systems (codes), seconds, title and text (es, en), videos per format {file, size, duration, poster} and
           stills per format; a shot appears once it has at least one clip or still.
  videos   the extended commercials are videos of kind "film" (per format and language) with an optional
           "subtitles" path when their WebVTT file exists.
  hero     per system, the stills of its opening shot by format, only when they exist.
The schema only grows (version stays 1); "generated" changes only when something else did.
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
sys.path.insert(0, os.path.join(ROOT, "bob", "tools"))

from shots import FORMATS, SHOTS, macro_order  # noqa: E402

from smartpot_hw import spec  # noqa: E402

POSTER_WIDTH = {"desktop": 960, "mobile": 540}
STILL_WIDTH = 1280
VIDEO = re.compile(
    r"^SmartPot_(?P<code>SP-[A-Z]+)_(?:(?P<crop>[A-Z]+)_)?(?P<kind>ad|film|assembly|turntable)"
    r"(?:_(?P<fmt>desktop|mobile))?(?:_(?P<lang>es|en))?\.mp4$"
)
# Foto de catálogo, encuadre por formato de pantalla (_desktop, _mobile) o detalle (_detail_<pieza>).
STILL = re.compile(
    r"^(?P<code>SP-[A-Z]+)_(?P<crop>[A-Z]+)(?:_(?P<format>desktop|mobile))?(?:_detail_(?P<detail>[a-z]+))?\.jpg$"
)
# Momento del video que sirve de póster: el producto entero, no un fundido ni un rótulo.
POSTER_AT = {"ad": 0.07, "film": 0.035, "assembly": 0.97, "turntable": 0.0}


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


def poster(path, moment, fmt, duration):
    out = os.path.join(ROOT, "web", "posters", os.path.basename(path)[:-4] + ".webp")
    if not fresh(out, path):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        at = max(0.0, min(duration - 0.1, duration * moment))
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
        item["poster"] = poster(
            os.path.join(ROOT, item["file"]), POSTER_AT[item["kind"]], item["format"], item["duration"]
        )
        vtt = os.path.join(ROOT, item["file"])[:-4] + ".vtt"
        if item["kind"] == "film" and os.path.exists(vtt):
            item["subtitles"] = rel(vtt)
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


def macro_stills(shot):
    """Fotos macro de una toma de Bob por formato de pantalla."""
    out = {}
    for fmt in FORMATS:
        path = os.path.join(ROOT, "renders", "SmartPot_macro_{}_{}.jpg".format(shot, fmt))
        if os.path.exists(path):
            out[fmt] = still(path)
    return out


def macros():
    """Tomas macro ya renderizadas, en el orden de los actos del comercial, con sus textos y sus sistemas."""
    items = []
    for shot in macro_order():
        data, found = SHOTS[shot], {}
        for fmt in FORMATS:
            path = os.path.join(ROOT, "videos", "SmartPot_macro_{}_{}.mp4".format(shot, fmt))
            if os.path.exists(path):
                size, duration = probe(path)
                image = poster(path, data["poster"], fmt, duration)
                found[fmt] = {"file": rel(path), "size": size, "duration": duration, "poster": image}
        photos = macro_stills(shot)
        if found or photos:
            items.append(
                {
                    "id": shot,
                    "kind": data["kind"],
                    "channel": data["channel"],
                    "systems": [spec.SYSTEMS[key]["code"] for key in data["systems"]],
                    "seconds": data["seconds"],
                    "title": data["title"],
                    "text": data["text"],
                    "videos": found,
                    "stills": photos,
                }
            )
    return items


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
            # La historia del comercial extendido reemplaza a la anterior solo cuando ya existe.
            for name in ("scroll_film_{}.json", "scroll_{}.json"):
                path = os.path.join(web, name.format(fmt))
                if os.path.exists(path):
                    scroll[fmt] = rel(path)
                    break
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
        hero = macro_stills("open_" + key)
        if hero:
            systems[-1]["hero"] = hero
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
        "macros": macros(),
    }
    path = os.path.join(ROOT, "web", "catalog.json")
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    # Sin cambios reales se conserva la fecha: así el catálogo no aparece modificado en cada ejecución.
    if {**old, "generated": None} == {**data, "generated": None}:
        data["generated"] = old["generated"]
    tmp = path + ".partial"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)
    print("CATALOG", len(data["macros"]), "macro shots", flush=True)


if __name__ == "__main__":
    main()
