"""Re-encode a rendered commercial from its frames (captions, scrim and WebP preview) without Blender.

Usage (from docs/hardware):  python blender/reencode_ad.py nft:desktop [tower:mobile ...]
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from smartpot_hw import spec, video  # noqa: E402


def reencode(key, fmt):
    code = spec.SYSTEMS[key]["code"]
    frames_dir = os.path.join(ROOT, "build", "frames", "{}_ad_{}".format(code, fmt))
    last = os.path.join(frames_dir, "f_{:04d}.png".format(spec.AD_ACTS[-1]))
    if not os.path.exists(last):
        raise SystemExit("Missing frames for {} {} in {}".format(code, fmt, frames_dir))
    base = os.path.join(ROOT, "videos", "SmartPot_{}_ad_{}".format(code, fmt))
    captions = spec.ad_captions(key)
    for lang in ("es", "en"):
        webp = base + ".webp" if lang == "es" else None
        video.encode(frames_dir, base + "_{}.mp4".format(lang), webp, spec.AD_FPS, captions, lang, "ad")


if __name__ == "__main__":
    for item in sys.argv[1:] or ["nft:desktop"]:
        name, _, fmt = item.partition(":")
        reencode(name, fmt or "desktop")
