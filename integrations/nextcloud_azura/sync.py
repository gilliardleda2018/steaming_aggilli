#!/usr/bin/env python3
"""One-way Nextcloud WebDAV -> AzuraCast synchronization (no remote deletes).

Run as root with /etc/aggilli-music/nextcloud-sync.env loaded.
Uses the same AzuraCast upload API as the existing Aggilli Music backend.
"""
import json
import os
import unicodedata
import subprocess
import tempfile
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree as ET

import httpx

DAV_BASE = "https://nuvem.aggillintelligence.com.br/remote.php/dav/files/aggilli-admin/"
DEFAULT_DAV_FOLDER = "musicas"


def webdav_folder_url():
    """Use the configured Nextcloud folder; never silently fall back on 403."""
    folder = os.environ.get("AGGILLI_WEBDAV_FOLDER", DEFAULT_DAV_FOLDER).strip().strip("/")
    if not folder or folder in {".", ".."} or "/" in folder or chr(92) in folder or "?" in folder or "#" in folder:
        raise RuntimeError("Invalid AGGILLI_WEBDAV_FOLDER; use one folder name")
    return DAV_BASE + quote(folder, safe="") + "/"


DAV_URL = webdav_folder_url()

AZURA = "http://127.0.0.1:8080/api/station/1"
API_KEY_FILE = Path("/etc/aggilli-music/azuracast-api-key")
STATE_FILE = Path("/var/lib/aggilli-music/nextcloud-azura-state.json")
MAX_BYTES = 2 * 1024**3
DAV = "{DAV:}"


SOURCE_EXTENSIONS = {".mp3", ".mp4", ".m4a", ".webm"}
# yt-dlp leaves per-stream fragments ("name.f251.webm") and unfinished merges
# ("name.temp.mp4") next to the final file; importing them creates duplicates.
PARTIAL_NAME = re.compile(r"\.(?:f\d+|temp)\.[a-z0-9]+$", re.IGNORECASE)


def importable(name):
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return False
    if PARTIAL_NAME.search(name):
        return False
    return Path(name).suffix.lower() in SOURCE_EXTENSIONS


# AzuraCast upload limit. Must match PHP_MAX_FILE_SIZE in /var/azuracast/azuracast.env;
# override with AGGILLI_UPLOAD_LIMIT_MB in /etc/aggilli-music/nextcloud-sync.env. Default unchanged.
def _upload_limit_bytes():
    raw = os.environ.get("AGGILLI_UPLOAD_LIMIT_MB", "100").strip()
    if not raw.isdecimal() or not 1 <= int(raw) <= 4096:
        raise RuntimeError("AGGILLI_UPLOAD_LIMIT_MB must be 1..4096")
    return int(raw) * 1024**2


UPLOAD_LIMIT_BYTES = _upload_limit_bytes()
# MP3 bitrates tried from best to smallest; 192 kbps stays the default.
MP3_BITRATES_KBPS = (192, 160, 128, 112, 96, 80, 64)


def choose_bitrate_kbps(duration_seconds):
    """Best MP3 bitrate whose output fits the upload limit with 5% headroom.

    Long mixes (e.g. 80 min) no longer exceed the limit at 192 kbps and get
    skipped forever; they are encoded at the highest bitrate that fits.
    Returns None when even 64 kbps would not fit (over ~3.6 h).
    """
    if not duration_seconds or duration_seconds <= 0:
        return MP3_BITRATES_KBPS[0]
    budget = UPLOAD_LIMIT_BYTES * 0.95
    for kbps in MP3_BITRATES_KBPS:
        if kbps * 1000 / 8 * duration_seconds <= budget:
            return kbps
    return None


def media_duration_seconds(source):
    """Duration reported by ffprobe, or None if it cannot be read."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(source)],
            check=True, timeout=120, capture_output=True, text=True,
        ).stdout.strip()
        return float(out)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def convert_to_mp3(source, target, kbps=192):
    """Extract the first audio stream of MP4, M4A or WebM as MP3 (192 kbps by default)."""
    subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
         "-map", "0:a:0", "-vn", "-codec:a", "libmp3lame", "-b:a", f"{kbps}k", str(target)],
        check=True, timeout=3600,
    )


def list_remote(client):
    xml = b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/><d:getcontentlength/><d:getetag/></d:prop></d:propfind>'
    response = client.request("PROPFIND", DAV_URL, headers={"Depth": "1", "Content-Type": "application/xml"}, content=xml)
    if response.status_code == 403:
        raise RuntimeError(
            "Nextcloud WebDAV HTTP 403: access denied to folder "
            + DAV_URL + " (check AGGILLI_WEBDAV_FOLDER and user permissions)"
        )
    response.raise_for_status()
    if response.status_code != 207:
        raise RuntimeError(f"WebDAV PROPFIND HTTP {response.status_code}")
    if len(response.content) > 8 * 1024**2:
        raise RuntimeError("WebDAV listing too large")
    root = ET.fromstring(response.content)
    result = []
    for item in root.findall(f"{DAV}response"):
        name = unquote(urlsplit(item.findtext(f"{DAV}href") or "").path).rstrip("/").split("/")[-1]
        props = item.find(f".//{DAV}prop")
        if not props or props.find(f"{DAV}resourcetype/{DAV}collection") is not None:
            continue
        if not importable(name):
            continue
        size = props.findtext(f"{DAV}getcontentlength") or ""
        if not size.isdecimal() or int(size) > MAX_BYTES or int(size) == 0:
            continue
        result.append((name, int(size), props.findtext(f"{DAV}getetag") or ""))
    return sorted(result)


def download(client, name, size, target):
    with client.stream("GET", DAV_URL + quote(name, safe="")) as r:
        r.raise_for_status()
        if r.status_code != 200:
            raise RuntimeError(f"Download HTTP {r.status_code}")
        count = 0
        with target.open("wb") as f:
            for chunk in r.iter_bytes(chunk_size=256 * 1024):
                count += len(chunk)
                if count > size or count > MAX_BYTES:
                    raise RuntimeError("Download exceeded expected size")
                f.write(chunk)
        if count != size:
            raise RuntimeError(f"Partial download: {count}/{size}")


def normalized_filename(name):
    ascii_name = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', '_', Path(ascii_name).stem.lower()).strip('_')


APPROVED_PLAYLISTS = (1, 2)


def media_playlists(media):
    return {p["id"] for p in media.get("playlists", []) if isinstance(p, dict) and isinstance(p.get("id"), int)}


def index_media(listing):
    """Group AzuraCast media by normalized file name (extension ignored)."""
    index = {}
    for media in listing:
        key = normalized_filename(Path(media.get("path", "")).name)
        index.setdefault(key, []).append(media)
    return index


def pick_media(candidates, output):
    """Return the single media for ``output``, or None when it cannot be told apart.

    The library may hold the same track as "name.mp3" and "name.mp4"; the MP3
    whose file name matches exactly is the one the player catalog uses.
    """
    if len(candidates) == 1:
        return candidates[0]
    exact = [m for m in candidates if Path(m.get("path", "")).name.lower() == output.lower()]
    return exact[0] if len(exact) == 1 else None


def assign_playlists(azura, headers, media_id, playlist_ids=APPROVED_PLAYLISTS, keep=()):
    """Assign approved station playlists using AzuraCast's documented media PUT.

    The PUT replaces the media's playlist list, so playlists in ``keep`` are sent
    along to avoid removing a track from playlists it already belongs to.
    """
    if not isinstance(media_id, int) or media_id <= 0:
        raise RuntimeError("Upload response did not provide a numeric media ID")
    response = azura.put(
        f"{AZURA}/file/{media_id}",
        headers=headers,
        json={"playlists": sorted(set(playlist_ids) | set(keep))},
    )
    response.raise_for_status()
    check = azura.get(AZURA + "/files", headers=headers)
    check.raise_for_status()
    media = next((x for x in check.json() if x.get("id") == media_id), None)
    if media is None:
        raise RuntimeError(f"Media {media_id} not found after playlist update")
    actual = {p["id"] for p in media.get("playlists", []) if isinstance(p, dict) and "id" in p}
    if not set(playlist_ids).issubset(actual):
        raise RuntimeError(f"Media {media_id}: playlist assignment not confirmed ({sorted(actual)})")
    print(f"PLAYLISTS OK: media {media_id} -> {sorted(actual)}", flush=True)


def save_state(state):
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    os.chmod(temp, 0o600)
    os.replace(temp, STATE_FILE)


def record_skip(state, name, etag, reason):
    """Remember a skipped file by etag so it is not downloaded every 15 min.
    A new version of the file (new etag) is tried again."""
    state[name] = {"etag": etag, "skipped": reason, "limit_mb": UPLOAD_LIMIT_BYTES // 1024**2}
    save_state(state)


def should_retry_skip(entry):
    """A skipped file is retried when the upload limit was raised since the skip."""
    return UPLOAD_LIMIT_BYTES // 1024**2 > int(entry.get("limit_mb") or 0)


def main():
    user = os.environ.get("AGGILLI_WEBDAV_USER")
    password = os.environ.get("AGGILLI_WEBDAV_APP_PASSWORD")
    if not user or not password:
        raise RuntimeError("Missing WebDAV environment credentials")
    key = API_KEY_FILE.read_text().strip()
    headers = {"X-API-Key": key}
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    limit = int(os.environ.get("AGGILLI_SYNC_MAX_FILES", "1"))
    if limit < 1 or limit > 100:
        raise RuntimeError("AGGILLI_SYNC_MAX_FILES must be 1..100")
    imported = 0
    with httpx.Client(auth=(user, password), timeout=httpx.Timeout(120, connect=15), follow_redirects=False) as cloud, httpx.Client(timeout=240) as azura:
        files = azura.get(AZURA + "/files", headers=headers)
        files.raise_for_status()
        existing = index_media(files.json())
        for name, size, etag in list_remote(cloud):
            if imported >= limit:
                break
            output = name if name.lower().endswith(".mp3") else Path(name).stem + ".mp3"
            key = normalized_filename(output)
            if key in existing:
                media = pick_media(existing[key], output)
                # Already in the library but outside the player playlists: link it
                # instead of skipping, so it reaches the catalog without re-uploading.
                if media is None:
                    print(f"SKIP ambiguous: {output}", flush=True)
                elif isinstance(media.get("id"), int) and not set(APPROVED_PLAYLISTS) <= media_playlists(media):
                    print(f"LINK existing: {output}", flush=True)
                    assign_playlists(azura, headers, media["id"], keep=media_playlists(media))
                    media["playlists"] = [{"id": i} for i in sorted(set(APPROVED_PLAYLISTS) | media_playlists(media))]
                    imported += 1
                else:
                    print(f"SKIP exists: {output}", flush=True)
                continue
            if name in state and state[name].get("etag") == etag:
                if not state[name].get("skipped"):
                    print(f"SKIP exists: {output}", flush=True)
                    continue
                if not should_retry_skip(state[name]):
                    print(f"SKIP {state[name]['skipped']} (recorded): {output}", flush=True)
                    continue
                print(f"RETRY after upload limit change: {output}", flush=True)
            print(f"SYNC: {name} -> {output}", flush=True)
            with tempfile.TemporaryDirectory(prefix="aggilli-sync-") as td:
                source = Path(td) / name
                download(cloud, name, size, source)
                if not name.lower().endswith(".mp3"):
                    duration = media_duration_seconds(source)
                    kbps = choose_bitrate_kbps(duration)
                    if kbps is None:
                        print(f"SKIP too long for upload limit ({duration:.0f} s): {output}", flush=True)
                        record_skip(state, name, etag, "too long for upload limit")
                        continue
                    if kbps != MP3_BITRATES_KBPS[0]:
                        print(f"BITRATE {kbps} kbps to fit upload limit ({duration:.0f} s): {output}", flush=True)
                    converted = Path(td) / output
                    convert_to_mp3(source, converted, kbps)
                    source = converted
                if source.stat().st_size > UPLOAD_LIMIT_BYTES:
                    print(f"SKIP exceeds upload limit: {output}", flush=True)
                    record_skip(state, name, etag, "exceeds upload limit")
                    continue
                with source.open("rb") as stream:
                    response = azura.post(AZURA + "/files/upload", headers=headers, files={"file": (output, stream, "audio/mpeg")})
                if response.status_code == 413:
                    # AzuraCast's own limit is lower than ours: record and move on,
                    # instead of aborting the run and blocking every later file.
                    mib = source.stat().st_size / 1024**2
                    print(f"SKIP rejected by AzuraCast (413, {mib:.0f} MiB; raise PHP_MAX_FILE_SIZE "
                          f"or set AGGILLI_UPLOAD_LIMIT_MB): {output}", flush=True)
                    record_skip(state, name, etag, "rejected by AzuraCast (413)")
                    continue
                response.raise_for_status()
                uploaded = response.json()
                if not isinstance(uploaded, dict):
                    raise RuntimeError("Unexpected AzuraCast upload response")
                media_id = uploaded.get("id")
                if not isinstance(media_id, int):
                    # Some installations return a wrapper; use the files listing
                    # to resolve the exact uploaded path rather than guessing.
                    listing = azura.get(AZURA + "/files", headers=headers)
                    listing.raise_for_status()
                    matches = [
                        x for x in listing.json()
                        if normalized_filename(Path(x.get("path", "")).name)
                        == normalized_filename(output)
                    ]
                    if len(matches) != 1:
                        raise RuntimeError("Cannot uniquely identify uploaded media")
                    media_id = matches[0].get("id")
                assign_playlists(azura, headers, media_id)
                existing[key] = [{"id": media_id, "path": output, "playlists": [{"id": i} for i in APPROVED_PLAYLISTS]}]
                imported += 1
                state[name] = {"etag": etag, "azuracast_filename": output}
                save_state(state)
                print(f"OK: {output}", flush=True)
        print(f"FINISHED: {imported} imported (limit {limit})", flush=True)


if __name__ == "__main__":
    main()
