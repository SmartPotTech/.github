"""Publish the hardware media to the R2 bucket behind media.smartpot.app through the Cloudflare API.

Usage (from docs/hardware):  python blender/publish_media.py [--dry-run] [--only videos/] [--verbose]
Needs CLOUDFLARE_API_TOKEN with Account · Workers R2 Storage: Edit and Zone · Cache Purge: Purge. Without
CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_ZONE_ID the token also needs Zone · Zone: Read to look them up.
Uploads only new or changed files (size and MD5 against the R2 ETag), paced under the API rate limit, and purges the
changed URLs from the CDN cache. The token is read from the environment and never printed.

It publishes web/, plans/, renders/ and the videos whose name carries the screen format, which includes the Bob
media: videos/SmartPot_macro_<id>_<format>.mp4, the films with their WebVTT subtitles (videos/*.vtt, served as
text/vtt), renders/SmartPot_macro_* and their posters in web/posters. Files still being written (.partial, .tmp)
are skipped. --dry-run without a token lists what would be published by folder, without comparing with R2.
"""

import argparse
import hashlib
import json
import mimetypes
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://api.cloudflare.com/client/v4"
BUCKET = "smartpot-cdn"
ZONE = "smartpot.app"
PUBLIC = "https://media.smartpot.app/"
FOLDERS = ("web", "videos", "plans", "renders")
# Solo videos con el formato de pantalla en el nombre (y sus subtítulos); los de nombre viejo no se publican.
VIDEO_OK = re.compile(r"_(desktop|mobile)(_(es|en))?\.(mp4|webp|vtt)$")
TYPES = {
    ".webp": "image/webp",
    ".glb": "model/gltf-binary",
    ".json": "application/json",
    ".mp4": "video/mp4",
    ".vtt": "text/vtt",
    ".jpg": "image/jpeg",
}
# Peticiones por segundo: la API admite 1200 cada 5 minutos por usuario.
RATE = 3.0

_lock = threading.Lock()
_next = [0.0]


def auth():
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not token:
        sys.exit("CLOUDFLARE_API_TOKEN is not set")
    return {"Authorization": "Bearer " + token}


def pace():
    with _lock:
        now = time.monotonic()
        wait = max(0.0, _next[0] - now)
        _next[0] = max(now, _next[0]) + 1.0 / RATE
    if wait:
        time.sleep(wait)


def call(headers, method, url, data=None, extra=None, tries=5):
    for attempt in range(tries):
        pace()
        req = urllib.request.Request(url, data=data, method=method, headers={**headers, **(extra or {})})
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as err:
            body = err.read()[:300].decode("utf-8", "replace")
            if err.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            # Solo la ruta del objeto: la URL completa no lleva secretos, pero así el registro queda corto.
            raise RuntimeError("{} {} -> {} {}".format(method, url.split("/objects/")[-1], err.code, body)) from None
        except (urllib.error.URLError, TimeoutError):
            if attempt < tries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    raise RuntimeError("{} {} failed".format(method, url))


def account_zone(headers):
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    zone = os.environ.get("CLOUDFLARE_ZONE_ID", "").strip()
    if account and zone:
        return account, zone
    data = call(headers, "GET", "{}/zones?name={}".format(API, ZONE))
    found = (data.get("result") or [None])[0]
    if not found:
        sys.exit("Zone {} not found: set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_ZONE_ID".format(ZONE))
    return account or found["account"]["id"], zone or found["id"]


def local_files():
    files = {}
    for folder in FOLDERS:
        for dirpath, _, names in os.walk(os.path.join(ROOT, folder)):
            for name in names:
                if name.startswith(".") or name.endswith((".tmp", ".partial")) or ".partial." in name:
                    continue
                if folder == "videos" and not VIDEO_OK.search(name):
                    continue
                path = os.path.join(dirpath, name)
                files[os.path.relpath(path, ROOT).replace(os.sep, "/")] = path
    return files


def remote_objects(headers, account):
    objects, cursor = {}, None
    while True:
        query = {"per_page": "1000"}
        if cursor:
            query["cursor"] = cursor
        url = "{}/accounts/{}/r2/buckets/{}/objects?{}".format(API, account, BUCKET, urllib.parse.urlencode(query))
        data = call(headers, "GET", url)
        for item in data.get("result", []):
            objects[item["key"]] = (int(item.get("size", -1)), (item.get("etag") or "").strip('"'))
        info = data.get("result_info") or {}
        cursor = info.get("cursor")
        if not info.get("is_truncated") or not cursor:
            return objects


def md5(path):
    digest = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upload(headers, account, key, path):
    ext = os.path.splitext(path)[1].lower()
    ctype = TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream"
    # El catálogo, los JSON y los subtítulos cambian con cada render: caché corta; el resto, un día en el navegador.
    cache = "public, max-age=60" if ext in (".json", ".vtt") else "public, max-age=86400"
    with open(path, "rb") as fh:
        body = fh.read()
    url = "{}/accounts/{}/r2/buckets/{}/objects/{}".format(API, account, BUCKET, urllib.parse.quote(key, safe="/"))
    call(headers, "PUT", url, body, {"Content-Type": ctype, "Cache-Control": cache})
    return key


def purge(headers, zone, keys):
    urls = [PUBLIC + urllib.parse.quote(k, safe="/") for k in keys]
    endpoint = "{}/zones/{}/purge_cache".format(API, zone)
    json_type = {"Content-Type": "application/json"}
    if len(urls) > 300:
        call(headers, "POST", endpoint, json.dumps({"purge_everything": True}).encode(), json_type)
        return "all"
    for i in range(0, len(urls), 30):
        call(headers, "POST", endpoint, json.dumps({"files": urls[i : i + 30]}).encode(), json_type)
    return len(urls)


def offline(args):
    """Simulacro sin token: qué se publicaría por carpeta, sin comparar con lo que ya está en R2."""
    files = {k: v for k, v in local_files().items() if k.startswith(args.only)}
    groups = {}
    for key, path in files.items():
        group = "videos/SmartPot_macro_*" if key.startswith("videos/SmartPot_macro_") else key.rsplit("/", 1)[0] + "/"
        if key.startswith("renders/SmartPot_macro_"):
            group = "renders/SmartPot_macro_*"
        if key.endswith(".vtt"):
            group = "videos/*.vtt"
        count, size = groups.get(group, (0, 0))
        groups[group] = (count + 1, size + os.path.getsize(path))
    print("dry run without CLOUDFLARE_API_TOKEN: local files only, not compared with R2", flush=True)
    for group, (count, size) in sorted(groups.items()):
        print("  {:48} {:5} files {:9.1f} MB".format(group, count, size / 1e6))
    if args.verbose:
        for key in sorted(files):
            ext = os.path.splitext(key)[1].lower()
            print("  {} [{}]".format(key, TYPES.get(ext) or mimetypes.guess_type(key)[0] or "application/octet-stream"))
    print("local {} files, {:.1f} MB".format(len(files), sum(s for _, s in groups.values()) / 1e6))


def main():
    ap = argparse.ArgumentParser(description="Publish docs/hardware media to the R2 bucket of media.smartpot.app")
    ap.add_argument("--dry-run", action="store_true", help="Only report what would be uploaded")
    ap.add_argument("--only", default="", help="Key prefix, for example videos/ or web/SP-POT/")
    ap.add_argument("--verbose", action="store_true", help="With --dry-run, print every key")
    args = ap.parse_args()
    if args.dry_run and not os.environ.get("CLOUDFLARE_API_TOKEN", "").strip():
        return offline(args)
    headers = auth()
    account, zone = account_zone(headers)
    files = {k: v for k, v in local_files().items() if k.startswith(args.only)}
    remote = remote_objects(headers, account)
    pending = []
    for key, path in sorted(files.items()):
        size = os.path.getsize(path)
        have = remote.get(key)
        if have and have[0] == size and (not have[1] or have[1] == md5(path)):
            continue
        pending.append((key, path, size, key in remote))
    total = sum(item[2] for item in pending)
    print(
        "local {} | in R2 {} | to upload {} ({:.1f} MB) | changed {}".format(
            len(files), len(remote), len(pending), total / 1e6, sum(1 for item in pending if item[3])
        ),
        flush=True,
    )
    if args.verbose:
        for key, _, size, existed in pending:
            print("  {} {} ({:.1f} MB)".format("changed" if existed else "new    ", key, size / 1e6))
    if args.dry_run or not pending:
        return
    done, failed = [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(upload, headers, account, key, path) for key, path, _, _ in pending]
        for i, future in enumerate(futures, 1):
            try:
                done.append(future.result())
            except Exception as err:  # noqa: BLE001
                failed.append(str(err))
            if i % 100 == 0:
                print("  {}/{}".format(i, len(pending)), flush=True)
    changed = [key for key, _, _, existed in pending if existed and key in done]
    purged = purge(headers, zone, changed) if changed else 0
    print("uploaded {} | failed {} | purged {}".format(len(done), len(failed), purged))
    for message in failed[:10]:
        print("  FAILED", message)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
