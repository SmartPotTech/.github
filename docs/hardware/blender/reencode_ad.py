"""Re-encode a rendered commercial from its frames (captions, scrim and WebP preview) without Blender.

Usage (from docs/hardware):  python blender/reencode_ad.py nft [tower ...]
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from smartpot_hw import spec, video  # noqa: E402


def reencode(key):
    code = spec.SYSTEMS[key]["code"]
    frames_dir = os.path.join(ROOT, "build", "frames", code + "_ad")
    last = os.path.join(frames_dir, "f_{:04d}.png".format(spec.AD_TIMELINE[-1]))
    if not os.path.exists(last):
        raise SystemExit("Missing frames for {} in {}".format(code, frames_dir))
    _, height = video.png_size(last)
    base = os.path.join(ROOT, "videos", "SmartPot_{}_ad".format(code))
    captions = spec.ad_captions(key)
    for lang in ("es", "en"):
        webp = base + ".webp" if lang == "es" else None
        video.encode(frames_dir, base + "_{}.mp4".format(lang), webp, spec.AD_FPS, captions, lang, "ad", height, 640)


if __name__ == "__main__":
    for name in sys.argv[1:] or ["nft"]:
        reencode(name)
