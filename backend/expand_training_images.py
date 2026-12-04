"""Expand ShiYe's licensed collage exemplars and face-rich training events.

Downloads are limited to Wikimedia Commons, and attribution/license records are
written alongside every imported image. New social-event photos are marked
``unlabeled`` in the E2E manifest: face count alone does not establish a
cross-view or identity label. PersonEdgeGAT can still use multi-face frames as
same-frame occlusion examples.
"""
from __future__ import annotations

import argparse
import concurrent.futures
from collections import Counter
import hashlib
import html
import io
import json
import re
import time
from pathlib import Path
from typing import Any, Iterable
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
EXEMPLAR_DIR = ROOT / "dataset/plog_exemplars"
BENCH_DIR = ROOT / "dataset/multiview_social_benchmark"
EVENTS_DIR = BENCH_DIR / "events"
MANIFEST_PATH = BENCH_DIR / "manifest.json"
YUNET_PATH = ROOT / "checkpoints/face_detection_yunet_2023mar.onnx"
EXEMPLAR_SOURCES = EXEMPLAR_DIR / "sources.jsonl"
PEOPLE_SOURCES = BENCH_DIR / "wikimedia_people_sources.jsonl"
EXPANSION_REPORT = ROOT / "results/training_image_expansion_report.json"
API_URL = "https://commons.wikimedia.org/w/api.php"
HEADERS = {
    "User-Agent": "ShiYeDatasetExpander/1.0 (academic prototype; Wikimedia Commons API user)"
}

PLOG_QUERIES = [
    "scrapbook page", "scrapbook spread", "photo scrapbook page",
    "handmade scrapbook layout", "family photo album page",
    "photo album scrapbook spread", "memory book scrapbook page",
    "junk journal page collage", "junk journal spread",
    "scrapbook photo collage", "polaroid scrapbook page",
    "zine collage layout", "photo zine spread", "journal collage scrapbook",
    "scrapbooking layout page", "scrapbook album layout",
    "handmade photo journal spread", "magazine photo collage layout",
    "photo diary scrapbook page", "scrapbook page design",
]

PEOPLE_EVENT_QUERIES = [
    ("wiki_people_friends_dinner", "friends dinner group"),
    ("wiki_people_campus_students", "college students group"),
    ("wiki_people_picnic_group", "friends picnic group"),
    ("wiki_people_workshop_team", "team workshop people"),
    ("wiki_people_festival_friends", "music festival friends"),
    ("wiki_people_cafe_chat", "friends cafe group"),
    ("wiki_people_graduation_group", "students graduation group"),
    ("wiki_people_party_group", "house party friends"),
    ("wiki_people_hiking_group", "hiking friends group"),
    ("wiki_people_market_visitors", "street market visitors"),
    ("wiki_people_art_class", "art class students"),
    ("wiki_people_band_rehearsal", "band rehearsal group"),
]


def request_bytes(url: str, timeout: int = 20) -> bytes:
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=timeout) as response:
        return response.read()


def commons_search(query: str, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    params = {
        "action": "query", "generator": "search", "gsrsearch": query,
        "gsrnamespace": 6, "gsrlimit": min(limit, 50),
        "gsroffset": offset,
        "prop": "imageinfo", "iiprop": "url|mime|extmetadata",
        "iiurlwidth": 640, "format": "json",
    }
    url = API_URL + "?" + urlencode(params)
    data = None
    for attempt in range(4):
        try:
            data = json.loads(request_bytes(url).decode("utf-8"))
            break
        except HTTPError as exc:
            if exc.code != 429 or attempt == 3:
                print(f"Commons search failed for {query!r}: {exc}", flush=True)
                return []
            retry_after = float(exc.headers.get("Retry-After", 0) or 0)
            time.sleep(max(retry_after, 2 ** attempt * .8))
        except Exception as exc:
            print(f"Commons search failed for {query!r}: {exc}", flush=True)
            return []
    if data is None:
        return []
    pages = data.get("query", {}).get("pages", {}).values()
    rows = []
    for page in pages:
        infos = page.get("imageinfo", [])
        if not infos:
            continue
        info = infos[0]
        if info.get("mime") not in {"image/jpeg", "image/png", "image/webp"}:
            continue
        ext = info.get("extmetadata", {})
        license_name = field(ext, "LicenseShortName")
        license_url = field(ext, "LicenseUrl")
        # Commons requires a free license or public-domain status for hosted media.
        if not license_name:
            continue
        title = page.get("title", "")
        wiki_title = quote(title.replace(" ", "_"), safe="()_:-")
        rows.append({
            "title": title,
            "pageid": page.get("pageid"),
            "downloadUrl": info.get("thumburl") or info.get("url"),
            "originalUrl": info.get("url"),
            "sourceUrl": f"https://commons.wikimedia.org/wiki/{wiki_title}",
            "license": license_name,
            "licenseUrl": license_url,
            "artist": field(ext, "Artist"),
            "credit": field(ext, "Credit"),
            "description": field(ext, "ImageDescription"),
        })
    return rows


def relevant_exemplar_title(row: dict[str, Any]) -> bool:
    """Reject query matches whose file title describes unrelated material."""
    title = row.get("title", "").lower()
    if any(term in title for term in ("junkers", "junk ship", "junk boat", "caricature", "engineering journal")):
        return False
    if "from mcguire scrapbook" in title and not any(term in title for term in ("page", "spread", "layout")):
        return False
    return any(term in title for term in (
        "scrapbook", "scrap book", "photo album", "family album", "album page",
        "junk journal", "photo collage", "collage", "zine", "polaroid journal",
    ))


def field(ext: dict[str, Any], key: str) -> str:
    raw = ext.get(key, {})
    value = raw.get("value", "") if isinstance(raw, dict) else str(raw or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(html.unescape(value).split())


def dhash(image: Image.Image, size: int = 8) -> int:
    gray = np.asarray(
        ImageOps.exif_transpose(image).convert("L").resize(
            (size + 1, size), Image.Resampling.BILINEAR
        )
    )
    value = 0
    for bit in (gray[:, 1:] > gray[:, :-1]).flat:
        value = (value << 1) | int(bit)
    return value


def near_duplicate(value: int, existing: set[int], max_distance: int = 5) -> bool:
    return any((value ^ other).bit_count() <= max_distance for other in existing)


def indexed_files(folder: Path, stem: str) -> list[Path]:
    return sorted(folder.glob(f"{stem}_*.jpg"), key=lambda p: p.name)


def read_seen(folder: Path) -> tuple[set[str], set[int]]:
    hashes: set[str] = set()
    perceptual: set[int] = set()
    for path in folder.iterdir() if folder.exists() else []:
        if not path.is_file() or path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        try:
            raw = path.read_bytes()
            hashes.add(hashlib.sha256(raw).hexdigest())
            with Image.open(io.BytesIO(raw)) as image:
                perceptual.add(dhash(image))
        except Exception:
            continue
    return hashes, perceptual


def existing_manifest_seen(manifest: dict[str, Any]) -> tuple[set[str], set[int]]:
    hashes: set[str] = set()
    perceptual: set[int] = set()
    for split in ("train", "val"):
        for items in manifest.get(split, {}).values():
            for item in items:
                path = Path(item.get("path", ""))
                if not path.is_absolute():
                    path = ROOT / path
                try:
                    raw = path.read_bytes()
                    hashes.add(hashlib.sha256(raw).hexdigest())
                    with Image.open(io.BytesIO(raw)) as image:
                        perceptual.add(dhash(image))
                except Exception:
                    continue
    return hashes, perceptual


def fetch_candidate(row: dict[str, Any]) -> tuple[dict[str, Any], bytes | None]:
    try:
        return row, request_bytes(row["downloadUrl"], timeout=18)
    except Exception:
        return row, None


def candidate_batches(rows: list[dict[str, Any]], size: int = 16) -> Iterable[list[dict[str, Any]]]:
    for offset in range(0, len(rows), size):
        yield rows[offset:offset + size]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")


def expand_exemplars(target_total: int) -> dict[str, int]:
    EXEMPLAR_DIR.mkdir(parents=True, exist_ok=True)
    existing = indexed_files(EXEMPLAR_DIR, "exemplar")
    seen_sha, seen_dhash = read_seen(EXEMPLAR_DIR)
    next_idx = max(
        [int(match.group(1)) for path in existing
         if (match := re.search(r"exemplar_(\d+)", path.stem))] + [-1]
    ) + 1
    if len(existing) >= target_total:
        return {"added": 0, "total": len(existing)}

    added = 0
    source_records: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for query in PLOG_QUERIES:
            if len(existing) + added >= target_total:
                break
            for offset in range(0, 250, 50):
                rows = [row for row in commons_search(query, 50, offset) if relevant_exemplar_title(row)]
                time.sleep(.55)
                if not rows:
                    break
                for batch in candidate_batches(rows):
                    for row, raw in pool.map(fetch_candidate, batch):
                        if len(existing) + added >= target_total:
                            break
                        if not raw:
                            continue
                        sha = hashlib.sha256(raw).hexdigest()
                        if sha in seen_sha:
                            continue
                        try:
                            with Image.open(io.BytesIO(raw)) as source:
                                image = ImageOps.exif_transpose(source).convert("RGB")
                            if min(image.size) < 160:
                                continue
                            perceptual_hash = dhash(image)
                            if near_duplicate(perceptual_hash, seen_dhash):
                                continue
                            image.thumbnail((640, 640), Image.Resampling.LANCZOS)
                            filename = f"exemplar_{next_idx:03d}.jpg"
                            image.save(EXEMPLAR_DIR / filename, "JPEG", quality=92, optimize=True)
                            seen_sha.add(sha)
                            seen_dhash.add(perceptual_hash)
                            source_records.append({
                                "file": filename, "sha256": sha, "dhash": f"{perceptual_hash:016x}",
                                "collection": "plog_exemplars", "query": query, **row,
                            })
                            next_idx += 1
                            added += 1
                        except Exception:
                            continue
                    if len(existing) + added >= target_total:
                        break
                if len(existing) + added >= target_total:
                    break
    write_jsonl(EXEMPLAR_SOURCES, source_records)
    return {"added": added, "total": len(existing) + added}


def face_count(image: Image.Image, detector: Any) -> tuple[int, list[list[float]]]:
    view = ImageOps.exif_transpose(image).convert("RGB")
    width, height = view.size
    if min(width, height) < 40:
        return 0, []
    detector.setInputSize((width, height))
    _, faces = detector.detect(cv2.cvtColor(np.asarray(view), cv2.COLOR_RGB2BGR))
    if faces is None:
        return 0, []
    # The crop must contain more than incidental tiny detections to be useful
    # to the downstream same-frame person graph training proxy.
    kept = [
        [float(x) for x in face[:15]] for face in faces
        if float(face[2]) >= 20 and float(face[3]) >= 20 and float(face[14]) >= .65
    ]
    return len(kept), kept


def expand_people_train_events(manifest: dict[str, Any], per_event: int) -> dict[str, int]:
    if not YUNET_PATH.is_file():
        raise FileNotFoundError(f"YuNet model is required: {YUNET_PATH}")
    seen_sha, seen_dhash = existing_manifest_seen(manifest)
    detector = cv2.FaceDetectorYN.create(str(YUNET_PATH), "", (320, 320), .65, .3)
    added_total = 0
    added_multi = 0
    source_records: list[dict[str, Any]] = []
    events_with_data = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for event, query in PEOPLE_EVENT_QUERIES:
            current = manifest.get("train", {}).get(event, [])
            remaining = max(0, per_event - len(current))
            if remaining == 0:
                continue
            rows = commons_search(query, 50)
            time.sleep(.55)
            event_added = 0
            evt_dir = EVENTS_DIR / "train" / event
            evt_dir.mkdir(parents=True, exist_ok=True)
            suffixes = [
                int(match.group(1)) for path in evt_dir.glob(f"{event}_*.jpg")
                if (match := re.search(r"_(\d+)$", path.stem))
            ]
            next_idx = max(suffixes + [-1]) + 1
            for batch in candidate_batches(rows):
                for row, raw in pool.map(fetch_candidate, batch):
                    if event_added >= remaining:
                        break
                    if not raw:
                        continue
                    sha = hashlib.sha256(raw).hexdigest()
                    if sha in seen_sha:
                        continue
                    try:
                        with Image.open(io.BytesIO(raw)) as source:
                            image = ImageOps.exif_transpose(source).convert("RGB")
                        if min(image.size) < 180 or max(image.size) / min(image.size) > 3:
                            continue
                        image.thumbnail((768, 768), Image.Resampling.LANCZOS)
                        count, boxes = face_count(image, detector)
                        if count < 2:
                            continue
                        perceptual_hash = dhash(image)
                        if near_duplicate(perceptual_hash, seen_dhash):
                            continue
                        filename = f"{event}_{next_idx:03d}.jpg"
                        out_path = evt_dir / filename
                        image.save(out_path, "JPEG", quality=92, optimize=True)
                        item = {
                            "path": str(out_path), "view": "unlabeled",
                            "base_id": f"{event}_{next_idx:03d}", "event": event,
                            "source": "wikimedia_commons_people",
                            "purpose": "person_edge_same_frame_occlusion_training_only",
                            "faces": count,
                        }
                        manifest.setdefault("train", {}).setdefault(event, []).append(item)
                        source_records.append({
                            "file": str(out_path.relative_to(ROOT)), "sha256": sha,
                            "dhash": f"{perceptual_hash:016x}", "faces": count,
                            "faceBoxesYuNet": boxes, "query": query, **row,
                        })
                        seen_sha.add(sha)
                        seen_dhash.add(perceptual_hash)
                        next_idx += 1
                        event_added += 1
                        added_total += 1
                        added_multi += 1
                    except Exception:
                        continue
                if event_added >= remaining:
                    break
            if event_added:
                events_with_data += 1
            print(f"{event}: +{event_added} / target {per_event}", flush=True)
    write_jsonl(PEOPLE_SOURCES, source_records)
    return {
        "addedFacePhotos": added_total, "addedMultiFacePhotos": added_multi,
        "eventsWithData": events_with_data,
        "totalTrainPhotos": sum(len(rows) for rows in manifest.get("train", {}).values()),
    }


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def jsonl_rows(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plog-target", type=int, default=260)
    parser.add_argument("--people-per-event", type=int, default=20)
    parser.add_argument("--skip-exemplars", action="store_true")
    parser.add_argument("--skip-people", action="store_true")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    outcome: dict[str, Any] = {}
    if not args.skip_exemplars:
        outcome["plog_exemplars"] = expand_exemplars(args.plog_target)
    if not args.skip_people:
        outcome["people_train"] = expand_people_train_events(manifest, args.people_per_event)
        atomic_json(MANIFEST_PATH, manifest)
    plog_sources = jsonl_rows(EXEMPLAR_SOURCES)
    people_sources = jsonl_rows(PEOPLE_SOURCES)
    candidate_sources = jsonl_rows(ROOT / "dataset/plog_exemplar_candidates/from_broad_search/sources.jsonl")
    snapshot = {
        "plogExemplars": {
            "activeTotal": len(indexed_files(EXEMPLAR_DIR, "exemplar")),
            "commonsSourceRecords": len(plog_sources),
            "licenseCounts": dict(Counter(row.get("license", "unknown") for row in plog_sources)),
            "quarantinedSearchCandidates": len(candidate_sources),
            "selection": "Commons title relevance filter, SHA-256 and dHash duplicate checks; broad unmatched results remain in a separate candidate folder.",
        },
        "peopleTrain": {
            "commonsSourceRecords": len(people_sources),
            "events": sorted({Path(row["file"]).parent.name for row in people_sources}),
            "detector": "YuNet face_detection_yunet_2023mar.onnx",
            "acceptance": {"minimumFaceCount": 2, "minimumFaceConfidence": .65,
                           "minimumFacePixels": 20, "role": "unlabeled; person-edge same-frame training only"},
        },
        "manifestCounts": {
            split: {"events": len(events), "photos": sum(len(items) for items in events.values())}
            for split, events in manifest.items() if isinstance(events, dict)
        },
        "curatedCrossViewPairs": json.loads((BENCH_DIR / "events/curated_pairs/curation_report.json").read_text(encoding="utf-8"))
        if (BENCH_DIR / "events/curated_pairs/curation_report.json").is_file() else None,
        "run": outcome or {"snapshotOnly": True},
    }
    atomic_json(EXPANSION_REPORT, snapshot)
    print(json.dumps(outcome, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
