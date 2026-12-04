"""Validate, group-split, and preview human-verified BTS / Reverse180 pairs.

Place one pair per folder in
``dataset/multiview_social_benchmark/events/curated_pairs/inbox/<pair_id>/``:

* ``shot_a.jpg`` and ``shot_b.jpg``
* ``meta.json`` with relation, human_verified, annotator, capture_group, source,
  license, and source_url (or ``license: team_original`` for original captures)

Optionally, clear central-divider diptychs in ``curated_pairs/collages/`` can
be split into unverified inbox suggestions. A person must label and approve
each suggestion. Only verified pairs enter train/val. Pair groups are assigned together using a
stable 80:20 split, and SHA-256 plus dHash checks prevent cross-split leakage
and overlap with the existing photo manifest. The inbox is never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "dataset/multiview_social_benchmark"
PAIR_ROOT = BENCH / "events/curated_pairs"
INBOX = PAIR_ROOT / "inbox"
SPLIT_INDEX = PAIR_ROOT / "group_splits.json"
REPORT_PATH = PAIR_ROOT / "curation_report.json"
PREVIEW_PATH = ROOT / "results/curated_pairs_preview.jpg"
CANDIDATE_PREVIEW_PATH = ROOT / "results/curated_pairs_candidates.jpg"
MANIFEST_PATH = BENCH / "manifest.json"
RELATIONS = {"bts", "reverse_180"}
IMAGE_NAMES = ("shot_a.jpg", "shot_b.jpg")


def digest_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def resolve_manifest_path(value: str) -> Path:
    path = Path(value)
    if path.is_file():
        return path
    return ROOT / path


def load_global_index() -> tuple[set[str], list[int]]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    hashes: set[str] = set()
    perceptual: list[int] = []
    for split in ("train", "val"):
        for items in manifest.get(split, {}).values():
            for item in items:
                path = resolve_manifest_path(item["path"])
                if not path.is_file():
                    continue
                try:
                    hashes.add(digest_file(path))
                    with Image.open(path) as source:
                        perceptual.append(dhash(source))
                except Exception:
                    continue
    for split in ("train", "val"):
        root = PAIR_ROOT / split
        for path in root.glob("*/*") if root.exists() else []:
            if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                try:
                    hashes.add(digest_file(path))
                    with Image.open(path) as source:
                        perceptual.append(dhash(source))
                except Exception:
                    continue
    return hashes, perceptual


def visible_image_check(path: Path) -> tuple[Image.Image | None, list[str]]:
    reasons: list[str] = []
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except Exception as exc:
        return None, [f"unreadable image: {exc}"]
    width, height = image.size
    if min(width, height) < 180:
        reasons.append("short edge below 180px")
    if max(width, height) / min(width, height) > 3:
        reasons.append("aspect ratio exceeds 3:1")
    gray = np.asarray(image.resize((96, 96), Image.Resampling.BILINEAR).convert("L"), dtype=np.float32)
    mean, std = float(gray.mean()), float(gray.std())
    if mean < 15 or mean > 240 or std < 12:
        reasons.append("nearly blank, black, or white image")
    # This is a quality gate, not a semantic/rights detector. The generated
    # contact sheet remains the required human check for text screenshots,
    # watermarks, and whether the two images truly form the claimed relation.
    return image, reasons


def nearest_distance(value: int, values: list[int]) -> int | None:
    if not values:
        return None
    return min((value ^ other).bit_count() for other in values)


def choose_split(group: str, assignments: dict[str, str], train_fraction: float, seed: int) -> str:
    if group in assignments:
        return assignments[group]
    value = int(hashlib.sha256(f"{seed}:{group}".encode()).hexdigest()[:16], 16) / 0xFFFFFFFFFFFFFFFF
    split = "train" if value < train_fraction else "val"
    assignments[group] = split
    return split


def clean_id(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_-")[:72]
    return cleaned or "pair"


def metadata_error(meta: dict[str, Any]) -> list[str]:
    errors = []
    relation = str(meta.get("relation", "")).strip().lower().replace("-", "_")
    if relation not in RELATIONS:
        errors.append("relation must be bts or reverse_180")
    if meta.get("human_verified") is not True:
        errors.append("human_verified must be true after checking both frames and the label")
    if not meta.get("annotator"):
        errors.append("annotator is required")
    if not meta.get("source"):
        errors.append("source is required")
    if not meta.get("license"):
        errors.append("license is required")
    if meta.get("license") != "team_original" and not meta.get("source_url"):
        errors.append("source_url is required for non-team-original material")
    return errors


def load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_preview(rows: list[dict[str, Any]]) -> None:
    PREVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        canvas = Image.new("RGB", (1200, 240), "#f2efe8")
        ImageDraw.Draw(canvas).text((36, 60), "No verified curated pairs yet. Add reviewed pairs to the inbox.",
                                    fill="#302b27", font=load_font(28))
        canvas.save(PREVIEW_PATH, quality=88)
        return
    columns, tile_w, tile_h, label_h = 2, 900, 300, 46
    rows_per_page = min(12, (len(rows) + columns - 1) // columns)
    canvas = Image.new("RGB", (columns * tile_w, rows_per_page * (tile_h + label_h)), "#eeeae3")
    draw = ImageDraw.Draw(canvas)
    for index, row in enumerate(rows[:rows_per_page * columns]):
        x = (index % columns) * tile_w
        y = (index // columns) * (tile_h + label_h)
        folder = Path(row["folder"])
        a_path = folder / IMAGE_NAMES[0]
        b_path = folder / IMAGE_NAMES[1]
        for offset, path in ((0, a_path), (tile_w // 2, b_path)):
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((tile_w // 2 - 12, tile_h - 12), Image.Resampling.LANCZOS)
            tile = Image.new("RGB", (tile_w // 2, tile_h), "#faf9f6")
            tile.paste(image, ((tile.width - image.width) // 2, (tile.height - image.height) // 2))
            canvas.paste(tile, (x + offset, y))
        relation = "BTS" if row["relation"] == "bts" else "Reverse180"
        draw.text((x + 10, y + tile_h + 8), f"{row['split']} · {relation} · {row['pair_id']} · group {row['capture_group']}",
                  fill="#292521", font=load_font(20))
    canvas.save(PREVIEW_PATH, quality=90)


def detect_divider(image: Image.Image) -> tuple[str, int] | None:
    """Find only a clear central white/black divider in a diptych image."""
    width, height = image.size
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    if width >= height:
        start, end = int(width * .35), int(width * .65)
        band = gray[int(height * .12):int(height * .88), :]
        scores = []
        for x in range(start, end):
            line = band[:, max(0, x - 2):min(width, x + 3)]
            mean, std = float(line.mean()), float(line.std())
            scores.append((std + min(abs(mean - 255), abs(mean)) * .12, x))
        orientation = "vertical"
    else:
        start, end = int(height * .35), int(height * .65)
        band = gray[:, int(width * .12):int(width * .88)]
        scores = []
        for y in range(start, end):
            line = band[max(0, y - 2):min(height, y + 3), :]
            mean, std = float(line.mean()), float(line.std())
            scores.append((std + min(abs(mean - 255), abs(mean)) * .12, y))
        orientation = "horizontal"
    score, position = min(scores)
    if score > 19:
        return None
    return orientation, position


def split_collage_inbox() -> tuple[int, int]:
    collage_dir = PAIR_ROOT / "collages"
    collage_dir.mkdir(parents=True, exist_ok=True)
    made = skipped = 0
    for path in sorted(p for p in collage_dir.iterdir()
                       if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}):
        destination = INBOX / ("candidate_" + clean_id(path.stem))
        if destination.exists():
            skipped += 1
            continue
        try:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            divider = detect_divider(image)
            if divider is None:
                skipped += 1
                continue
            orientation, position = divider
            width, height = image.size
            if orientation == "vertical":
                first = image.crop((0, 0, position, height))
                second = image.crop((position + 1, 0, width, height))
            else:
                first = image.crop((0, 0, width, position))
                second = image.crop((0, position + 1, width, height))
            if min(first.size) < 180 or min(second.size) < 180:
                skipped += 1
                continue
            sidecar = path.with_suffix(".json")
            try:
                provenance = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
            except Exception:
                provenance = {}
            destination.mkdir(parents=True)
            first.save(destination / "shot_a.jpg", "JPEG", quality=94, optimize=True)
            second.save(destination / "shot_b.jpg", "JPEG", quality=94, optimize=True)
            meta = {
                **provenance,
                "relation": None,
                "human_verified": False,
                "annotator": None,
                "capture_group": provenance.get("capture_group", path.stem),
                "source": provenance.get("source", "source_review_required"),
                "license": provenance.get("license", "license_review_required"),
                "source_url": provenance.get("source_url"),
                "suggested_from": str(path.relative_to(ROOT)),
                "divider": {"orientation": orientation, "positionPx": position},
                "review_required": ["confirm the split", "assign bts or reverse_180", "verify source and license"],
            }
            (destination / "meta.json").write_text(
                json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            made += 1
        except Exception:
            skipped += 1
    return made, skipped


def make_candidate_preview() -> int:
    candidates = []
    for folder in sorted(path for path in INBOX.iterdir() if path.is_dir()) if INBOX.exists() else []:
        if all((folder / name).is_file() for name in IMAGE_NAMES):
            candidates.append(folder)
    if not candidates:
        return 0
    tile_w, tile_h, label_h, columns = 800, 260, 40, 2
    page_size = min(16, len(candidates))
    rows = (page_size + columns - 1) // columns
    canvas = Image.new("RGB", (columns * tile_w, rows * (tile_h + label_h)), "#f0ede7")
    draw = ImageDraw.Draw(canvas)
    for index, folder in enumerate(candidates[:page_size]):
        x, y = (index % columns) * tile_w, (index // columns) * (tile_h + label_h)
        for offset, name in ((0, IMAGE_NAMES[0]), (tile_w // 2, IMAGE_NAMES[1])):
            with Image.open(folder / name) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((tile_w // 2 - 8, tile_h - 8), Image.Resampling.LANCZOS)
            tile = Image.new("RGB", (tile_w // 2, tile_h), "#fff")
            tile.paste(image, ((tile.width - image.width) // 2, (tile.height - image.height) // 2))
            canvas.paste(tile, (x + offset, y))
        draw.text((x + 10, y + tile_h + 7), f"PENDING REVIEW · {folder.name}",
                  fill="#292521", font=load_font(18))
    canvas.save(CANDIDATE_PREVIEW_PATH, quality=90)
    return page_size


def persisted_pairs() -> list[dict[str, Any]]:
    rows = []
    for split in ("train", "val"):
        root = PAIR_ROOT / split
        for folder in sorted(path for path in root.iterdir() if path.is_dir()) if root.exists() else []:
            try:
                meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
            except Exception:
                continue
            if (meta.get("human_verified") is True and meta.get("relation") in RELATIONS
                    and all((folder / name).is_file() for name in IMAGE_NAMES)):
                rows.append({
                    "pair_id": meta.get("pair_id", folder.name),
                    "capture_group": meta.get("capture_group", folder.name),
                    "split": split, "relation": meta["relation"], "folder": str(folder),
                    "source": meta.get("source", "unknown"), "license": meta.get("license", "unknown"),
                })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-fraction", type=float, default=.8)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--max-dhash-distance", type=int, default=5)
    parser.add_argument("--split-collages", action="store_true",
                        help="Split only clear central dividers from curated_pairs/collages into unverified inbox candidates.")
    args = parser.parse_args()
    if not 0.5 <= args.train_fraction < 1:
        parser.error("--train-fraction must be in [0.5, 1)")

    INBOX.mkdir(parents=True, exist_ok=True)
    split_suggestions = split_collage_inbox() if args.split_collages else (0, 0)
    for split in ("train", "val"):
        (PAIR_ROOT / split).mkdir(parents=True, exist_ok=True)
    assignments = json.loads(SPLIT_INDEX.read_text(encoding="utf-8")) if SPLIT_INDEX.exists() else {}
    known_sha, known_dhash = load_global_index()
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    candidates = sorted(path for path in INBOX.iterdir() if path.is_dir())

    for folder in candidates:
        pair_id = clean_id(folder.name)
        try:
            meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        except Exception as exc:
            rejected.append({"pairId": pair_id, "reasons": [f"invalid meta.json: {exc}"]})
            continue
        reasons = metadata_error(meta)
        relation = str(meta.get("relation", "")).strip().lower().replace("-", "_")
        images: list[Image.Image] = []
        new_hashes: list[str] = []
        new_dhashes: list[int] = []
        if not reasons:
            for name in IMAGE_NAMES:
                path = folder / name
                if not path.is_file():
                    reasons.append(f"missing {name}")
                    continue
                image, image_reasons = visible_image_check(path)
                reasons.extend(f"{name}: {reason}" for reason in image_reasons)
                if image is None:
                    continue
                sha = digest_file(path)
                perceptual_hash = dhash(image)
                if sha in known_sha or sha in new_hashes:
                    reasons.append(f"{name}: SHA-256 duplicate already exists")
                distance = nearest_distance(perceptual_hash, known_dhash + new_dhashes)
                if distance is not None and distance <= args.max_dhash_distance:
                    reasons.append(f"{name}: dHash near-duplicate (distance {distance})")
                images.append(image)
                new_hashes.append(sha)
                new_dhashes.append(perceptual_hash)
        if not reasons and len(images) == 2:
            group = clean_id(str(meta.get("capture_group") or pair_id))
            split = choose_split(group, assignments, args.train_fraction, args.seed)
            destination = PAIR_ROOT / split / pair_id
            if destination.exists():
                rejected.append({"pairId": pair_id, "reasons": [f"destination already exists: {destination}"]})
                continue
            destination.mkdir(parents=True)
            for source_image, name in zip(images, IMAGE_NAMES):
                source_image.save(destination / name, "JPEG", quality=94, optimize=True)
            normalized_meta = {
                **meta,
                "relation": relation,
                "pair_id": pair_id,
                "capture_group": group,
                "split": split,
                "annotation_status": "human_verified",
            }
            (destination / "meta.json").write_text(
                json.dumps(normalized_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            known_sha.update(new_hashes)
            known_dhash.extend(new_dhashes)
            accepted.append({
                "pair_id": pair_id, "capture_group": group, "split": split,
                "relation": relation, "folder": str(destination),
                "source": meta["source"], "license": meta["license"],
            })
        else:
            rejected.append({"pairId": pair_id, "reasons": reasons or ["pair must contain exactly two readable images"]})

    SPLIT_INDEX.write_text(json.dumps(assignments, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    all_pairs = persisted_pairs()
    candidate_preview_count = make_candidate_preview()
    counts = {
        split: {relation: sum(row["split"] == split and row["relation"] == relation for row in all_pairs)
                for relation in sorted(RELATIONS)}
        for split in ("train", "val")
    }
    groups = {split: len({row["capture_group"] for row in all_pairs if row["split"] == split})
              for split in ("train", "val")}
    report = {
        "inputPairFolders": len(candidates), "acceptedThisRun": len(accepted),
        "acceptedTotal": len(all_pairs),
        "collageCandidatesCreated": split_suggestions[0],
        "collagesSkipped": split_suggestions[1],
        "unverifiedCandidatesInPreview": candidate_preview_count,
        "rejectedThisRun": len(rejected), "acceptedRelationCounts": counts,
        "acceptedCaptureGroups": groups,
        "acceptedThisRunDetails": accepted, "rejected": rejected,
        "deduplication": {"sha256": True, "dhashMaxDistance": args.max_dhash_distance,
                          "comparedAgainst": "all existing train/val manifest images and accepted curated pairs"},
        "splitProtocol": {"groupIsolated": True, "trainFraction": args.train_fraction, "seed": args.seed},
        "humanReview": "Before training, inspect results/curated_pairs_preview.jpg for correct relation labels, text-only screenshots, and large watermarks.",
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    make_preview(all_pairs)
    print(json.dumps({k: report[k] for k in ("inputPairFolders", "acceptedThisRun", "acceptedTotal", "rejectedThisRun",
                                               "collageCandidatesCreated", "collagesSkipped", "unverifiedCandidatesInPreview",
                                               "acceptedRelationCounts", "acceptedCaptureGroups")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
