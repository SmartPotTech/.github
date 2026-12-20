"""Render every SmartPot hardware deliverable in order (one Blender process per job).

Usage (from docs/hardware):  python blender/render_all.py [--only stills,ads] [--systems nft,tower]
Jobs whose main output already exists are skipped; pass --force to redo them.
Several runners can work at once: each job takes a lock in build/locks, so two runners never take the same job.
"""

import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")
SYSTEMS = {"pot": "SP-POT", "nft": "SP-NFT", "tower": "SP-TWR", "raft": "SP-RFT"}
FIRST_CROP = {"pot": "TOMATO", "nft": "LETTUCE", "tower": "STRAWBERRY", "raft": "LETTUCE"}


def jobs(systems):
    out = []
    for key in systems:
        code = SYSTEMS[key]
        out.append(
            (
                "stills",
                key,
                ["--system", key, "--save", "--stills", "--details", "--plan"],
                os.path.join(ROOT, "models", "SmartPot_{}.blend".format(code)),
            )
        )
    out.append(
        (
            "stills",
            "control",
            ["--system", "control", "--stills", "--plan", "--res", "1200x1500"],
            os.path.join(ROOT, "build", "plan", "SP-CTL", "views.json"),
        )
    )
    out.append(
        (
            "stills",
            "all",
            ["--system", "all", "--res", "2400x1100"],
            os.path.join(ROOT, "build", "stills", "SmartPot_lineup.png"),
        )
    )
    for fmt in ("desktop", "mobile"):
        for key in systems:
            code = SYSTEMS[key]
            out.append(
                (
                    "assembly",
                    "{}_{}".format(key, fmt),
                    ["--system", key, "--assembly", "--format", fmt],
                    os.path.join(ROOT, "videos", "SmartPot_{}_assembly_{}_en.mp4".format(code, fmt)),
                )
            )
    # Comerciales: primero todos en escritorio y luego en móvil.
    for fmt in ("desktop", "mobile"):
        for key in systems:
            code = SYSTEMS[key]
            out.append(
                (
                    "ads",
                    "{}_{}".format(key, fmt),
                    ["--system", key, "--ad", "--format", fmt],
                    os.path.join(ROOT, "videos", "SmartPot_{}_ad_{}_en.mp4".format(code, fmt)),
                )
            )
    for key in systems:
        code = SYSTEMS[key]
        out.append(("modes", key, ["--system", key, "--web-modes"], os.path.join(ROOT, "web", code, "modes.json")))
    for fmt in ("desktop", "mobile"):
        for key in systems:
            code = SYSTEMS[key]
            out.append(
                (
                    "turntable",
                    "{}_{}".format(key, fmt),
                    ["--system", key, "--video", "--format", fmt],
                    os.path.join(ROOT, "videos", "SmartPot_{}_{}_turntable_{}.mp4".format(code, FIRST_CROP[key], fmt)),
                )
            )
    for key in systems:
        code = SYSTEMS[key]
        out.append(("web", key, ["--system", key, "--web"], os.path.join(ROOT, "web", code, "manifest.json")))
    return out


def publish_renders():
    """Copia las fotos de build/stills a renders/ como JPEG (los PNG de 16 bits pesan demasiado)."""
    src_dir = os.path.join(ROOT, "build", "stills")
    dst_dir = os.path.join(ROOT, "renders")
    if not os.path.isdir(src_dir):
        return
    os.makedirs(dst_dir, exist_ok=True)
    for name in sorted(os.listdir(src_dir)):
        if not name.endswith(".png"):
            continue
        src = os.path.join(src_dir, name)
        dst = os.path.join(dst_dir, name[:-4] + ".jpg")
        if os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src):
            continue
        subprocess.run(
            [
                "magick",
                src,
                "-background",
                "white",
                "-alpha",
                "remove",
                "-resize",
                "2400x2400>",
                "-sampling-factor",
                "4:2:0",
                "-quality",
                "90",
                "-strip",
                dst,
            ],
            check=True,
        )
        print("jpeg", name, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="Comma-separated job kinds: stills,assembly,ads,modes,turntable,web")
    ap.add_argument("--systems", default="nft,tower,pot,raft")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--formats", default="", help="Comma-separated video formats (desktop,mobile); default: all")
    args = ap.parse_args()
    kinds = set(filter(None, args.only.split(",")))
    formats = set(filter(None, args.formats.split(",")))
    for kind, key, argv, marker in jobs(args.systems.split(",")):
        if kinds and kind not in kinds:
            continue
        # El formato va al final de la clave (pot_mobile); los trabajos sin formato (fotos, modos, web) siempre entran.
        fmt = key.rsplit("_", 1)[-1]
        if formats and fmt in ("desktop", "mobile") and fmt not in formats:
            continue
        if os.path.exists(marker) and not args.force:
            print("skip", kind, key, flush=True)
            continue
        lock = take_lock(kind, key)
        if lock is None:
            print("busy", kind, key, flush=True)
            continue
        try:
            # Otro carril pudo terminarlo mientras este esperaba.
            if os.path.exists(marker) and not args.force:
                print("skip", kind, key, flush=True)
                continue
            run_job(kind, key, argv)
        finally:
            os.remove(lock)
    publish_renders()


def take_lock(kind, key):
    """Reserva un trabajo creando su candado de forma exclusiva; None si otro carril ya lo tiene."""
    lock_dir = os.path.join(ROOT, "build", "locks")
    os.makedirs(lock_dir, exist_ok=True)
    path = os.path.join(lock_dir, "{}_{}.lock".format(kind, key))
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        # Un carril que murió (falta de memoria, corte) deja su candado: se recupera si su proceso ya no existe.
        if not stale_lock(path):
            return None
        os.remove(path)
        print("stale lock", os.path.basename(path), flush=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return None
    with os.fdopen(fd, "w") as fh:
        fh.write(str(os.getpid()))
    return path


def stale_lock(path):
    """True si el proceso que dejó el candado ya terminó (o el archivo no trae un PID legible)."""
    try:
        with open(path, encoding="utf-8") as fh:
            pid = int(fh.read().strip())
    except (OSError, ValueError):
        return True
    return not process_alive(pid)


def process_alive(pid):
    if os.name == "nt":
        # En Windows os.kill(pid, 0) terminaría el proceso: se consulta su código de salida.
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def run_job(kind, key, argv):
    t0 = time.time()
    print("run ", kind, key, flush=True)
    cmd = [BLENDER, "-b", "--factory-startup", "-P", os.path.join(HERE, "build.py"), "--"] + argv
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = [
        ln
        for ln in res.stdout.splitlines()
        if ln.startswith(("RENDERED", "ENCODED", "GLB", "PLAN", "SAVED", "WEB", "Traceback", "Error"))
    ]
    print("done", kind, key, "{:.0f}s".format(time.time() - t0), "rc", res.returncode, flush=True)
    for ln in tail[-6:]:
        print("     ", ln, flush=True)
    if res.returncode != 0 or any("Traceback" in ln for ln in res.stdout.splitlines() + res.stderr.splitlines()):
        print(res.stdout[-3000:], res.stderr[-3000:], file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
