"""Step 1: Extract real rotated photo boxes & clustered text blocks from 653 clean HQ Plogs.

Outputs:
  1. dataset/plog_exemplars_hq/real_layouts_v4.json
     Structured layout candidates with source/style-stratified, author/note-isolated splits,
     source likes weights, rotated photo geometry (cx, cy, w, h, rotation), and clustered text blocks.
  2. results/plog_v4/real_layouts_audit_sheet.jpg
     24-sample visual contact sheet (red = rotated photo boxes, cyan = clustered text blocks)
     for human/visual quality verification BEFORE training Step 2 (ShiYePlogGenNet).
"""
from __future__ import annotations

import json
import math
import os
import time
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Tuple

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "dataset/plog_exemplars_hq/clean_manifest.json"
OUT_JSON = ROOT / "dataset/plog_exemplars_hq/real_layouts_v4.json"
OUT_DIR = ROOT / "results/plog_v4"
OUT_SHEET = OUT_DIR / "real_layouts_audit_sheet.jpg"


def _box_iou(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax1 + aw, bx1 + bw), min(ay1 + ah, by1 + bh)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    union = aw * ah + bw * bh - inter
    return inter / max(1e-8, union)


def _box_overlap_min(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax1 + aw, bx1 + bw), min(ay1 + ah, by1 + bh)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    return inter / max(1e-8, min(aw * ah, bw * bh))


def _canonical_min_area_rect(contour: np.ndarray, w: int, h: int) -> Dict[str, float]:
    """Fit cv2.minAreaRect and normalize angle into [-45, +45] degrees."""
    (cx, cy), (rw, rh), angle = cv2.minAreaRect(contour)
    # OpenCV angle conventions vary by version; normalize so angle is minimal tilt from horizontal/vertical
    if angle < -45.0:
        angle += 90.0
        rw, rh = rh, rw
    elif angle > 45.0:
        angle -= 90.0
        rw, rh = rh, rw
    # Clamp extreme noisy angles unless contour is clearly rectangular
    if abs(angle) > 25.0:
        x, y, bw, bh = cv2.boundingRect(contour)
        return {
            "cx": round((x + bw / 2) / w, 4),
            "cy": round((y + bh / 2) / h, 4),
            "w": round(bw / w, 4),
            "h": round(bh / h, 4),
            "rotation": 0.0,
            "aabb": [x / w, y / h, bw / w, bh / h],
        }
    if abs(angle) < 1.2:
        angle = 0.0
    x, y, bw, bh = cv2.boundingRect(contour)
    return {
        "cx": round(cx / w, 4),
        "cy": round(cy / h, 4),
        "w": round(rw / w, 4),
        "h": round(rh / h, 4),
        "rotation": round(float(angle), 2),
        "aabb": [x / w, y / h, bw / w, bh / h],
    }


def extract_photo_boxes(img_path: Path, ocr_boxes: List[List[float]], return_diagnostics: bool = False):
    """Local multiscale photograph/card extraction; OCR clustering is untouched."""
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from backend import real_plog_photo_detection as detector
    if detector._MODEL is None:
        from ultralytics import FastSAM
        from ultralytics.utils.ops import scale_masks
        from types import SimpleNamespace

        class CPUFastSAM(FastSAM):
            def predict(self, source=None, **kwargs):
                kwargs.update(device="cpu", imgsz=512, retina_masks=False,
                              max_det=60, conf=0.35, iou=0.7)
                results = super().predict(source, **kwargs)
                aligned = []
                for result in results:
                    masks = None
                    if result.masks is not None:
                        # Undo inference letterboxing before fitting original-image geometry.
                        data = scale_masks(result.masks.data[None].float(), source.shape[:2])[0]
                        masks = SimpleNamespace(data=data)
                    aligned.append(SimpleNamespace(masks=masks, boxes=result.boxes))
                return aligned

        detector._MODEL = CPUFastSAM(str(ROOT / "dataset/pretrained/FastSAM-s.pt"))
    photos, coverage, diagnostics = detector.detect(img_path, ocr_boxes)
    diagnostics.update(device="cpu", inferenceConfig={"imgsz":512, "retina_masks":False,
                       "max_det":60, "conf":0.35, "iou":0.7},
                       cachePolicy="reuse_existing_masks_without_reinference")
    return (photos, coverage, diagnostics) if return_diagnostics else (photos, coverage)


def cluster_text_blocks(ocr_lines: List[Dict[str, Any]], photo_boxes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Group nearby OCR lines into real scrapbook text blocks (filtering tiny noise)."""
    clean_lines = []
    for line in ocr_lines or []:
        txt = (line.get("text") or "").strip()
        box = line.get("box")
        if not txt or not box or len(box) != 4:
            continue
        if len(txt) <= 1 and float(line.get("confidence", 0.0)) < 0.8:
            continue
        x, y, bw, bh = [float(v) for v in box]
        if bw * bh < 0.00018:
            continue
        clean_lines.append({"text": txt, "box": [x, y, bw, bh], "conf": float(line.get("confidence", 0.5))})

    clean_lines.sort(key=lambda r: (r["box"][1], r["box"][0]))
    clusters: List[List[Dict[str, Any]]] = []
    for item in clean_lines:
        x, y, bw, bh = item["box"]
        placed = False
        for cl in clusters:
            xs = [r["box"][0] for r in cl]
            ys = [r["box"][1] for r in cl]
            x2s = [r["box"][0] + r["box"][2] for r in cl]
            y2s = [r["box"][1] + r["box"][3] for r in cl]
            cx1, cy1, cx2, cy2 = min(xs), min(ys), max(x2s), max(y2s)
            # Merge if vertically close and horizontally overlapping/aligned
            v_gap = y - cy2
            h_overlap = min(x + bw, cx2) - max(x, cx1)
            avg_h = max(bh, (cy2 - cy1) / max(1, len(cl)))
            if -0.02 <= v_gap <= avg_h * 1.45 and (h_overlap > -0.04 or abs(x - cx1) < 0.06):
                cl.append(item)
                placed = True
                break
        if not placed:
            clusters.append([item])

    blocks: List[Dict[str, Any]] = []
    for cl in clusters:
        x1 = min(r["box"][0] for r in cl)
        y1 = min(r["box"][1] for r in cl)
        x2 = max(r["box"][0] + r["box"][2] for r in cl)
        y2 = max(r["box"][1] + r["box"][3] for r in cl)
        bw, bh = max(1e-4, x2 - x1), max(1e-4, y2 - y1)
        joined = " ".join(r["text"] for r in cl)
        on_photo = any(_box_overlap_min((x1, y1, bw, bh), tuple(p["aabb"])) > 0.55 for p in photo_boxes)
        blocks.append({
            "cx": round(x1 + bw / 2, 4),
            "cy": round(y1 + bh / 2, 4),
            "w": round(bw, 4),
            "h": round(bh, 4),
            "aabb": [round(x1, 4), round(y1, 4), round(bw, 4), round(bh, 4)],
            "lineCount": len(cl),
            "charCount": len(joined.replace(" ", "")),
            "isVertical": bh > bw * 1.65 and len(cl) <= 2,
            "isTitle": (bh / max(1, len(cl)) >= 0.042) or (y1 < 0.16 and bw > 0.20),
            "onPhoto": on_photo,
            "sampleText": joined[:40],
        })
    blocks.sort(key=lambda b: (b["aabb"][1], b["aabb"][0]))
    return blocks[:10]


def draw_audit_sheet(records: List[Dict[str, Any]], out_path: Path, count: int = 24) -> None:
    """Render a 6x4 visual inspection sheet: red=rotated photos, cyan=text blocks."""
    # Freeze the original audit IDs even when an example is no longer usable.
    ids = json.loads((OUT_DIR / 'audit_sample_ids.json').read_text())
    by_id = {r['id']: r for r in records}
    picked = [by_id[id] for id in ids[:count] if id in by_id]
    if not picked:
        return

    cols = 6
    rows = math.ceil(len(picked) / cols)
    cell_w, cell_h = 240, 340
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), "#f3efe6")
    draw = ImageDraw.Draw(sheet)

    for idx, rec in enumerate(picked):
        col, row = idx % cols, idx // cols
        ox, oy = col * cell_w + 10, row * cell_h + 8
        im = Image.open(rec["path"]).convert("RGB")
        im.thumbnail((220, 290), Image.Resampling.LANCZOS)
        iw, ih = im.size
        sheet.paste(im, (ox, oy))

        # Draw rotated photo boxes in bright red
        for p in rec["photos"]:
            pts = np.asarray(p['quad']) * [iw, ih] if p.get('quad') else cv2.boxPoints(((p["cx"] * iw, p["cy"] * ih), (p["w"] * iw, p["h"] * ih), p["rotation"]))
            poly = [(ox + float(px), oy + float(py)) for px, py in pts]
            draw.polygon(poly, outline="#ff3b30", width=2)

        # Draw clustered text blocks in cyan
        for t in rec["texts"]:
            tx, ty, tw, th = t["aabb"]
            draw.rectangle((ox + tx * iw, oy + ty * ih, ox + (tx + tw) * iw, oy + (ty + th) * ih), outline="#00c7be", width=2)

        likes_str = f"♥{rec['likes']}" if rec["likes"] is not None else "Canva"
        caption = f"{idx+1:02d} P:{len(rec['photos'])} T:{len(rec['texts'])} cov:{int(rec['photoCoverage']*100)}% {likes_str}"
        draw.text((ox, oy + ih + 6), caption, fill="#1c1917")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=92)


def _extract_one(item):
    cv2.setNumThreads(1)
    try:
        boxes=[line['box'] for line in item.get('ocrLines',[]) if line.get('box') and len(line['box'])==4]
        return (*extract_photo_boxes(Path(item['path']),boxes,return_diagnostics=True),None)
    except Exception as error:
        return [],0.,{},str(error)


def main() -> None:
    started=time.monotonic()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    images = [r for r in manifest["images"] if r.get("trainingApproved")]
    records: List[Dict[str, Any]] = []
    stats = {"total": 0, "usable": 0, "bySplit": {"train": 0, "val": 0, "test": 0}}
    errors = []

    workers=1
    detected=map(_extract_one,images)
    for item,payload in zip(images,detected):
        path = Path(item["path"])
        if not path.is_file():
            continue
        stats["total"] += 1
        ocr_lines = item.get("ocrLines") or []
        ocr_boxes = [l["box"] for l in ocr_lines if l.get("box") and len(l["box"]) == 4]
        try:
            photos, photo_cov, diagnostics, error = payload
            if error:raise ValueError(error)
        except Exception as error:
            errors.append({'id':item['id'],'error':str(error)})
            continue
        texts = cluster_text_blocks(ocr_lines, photos)
        text_area = round(sum(t["w"] * t["h"] for t in texts), 4)

        overlap_pairs = 0
        for i in range(len(photos)):
            for j in range(i + 1, len(photos)):
                if _box_overlap_min(tuple(photos[i]["aabb"]), tuple(photos[j]["aabb"])) > 0.03:
                    overlap_pairs += 1

        mean_rot = round(sum(abs(p["rotation"]) for p in photos) / max(1, len(photos)), 2)
        usable = (2 <= len(photos) <= 7) and (0.22 <= photo_cov <= 0.88)
        likes = item.get("likes")
        like_weight = round(math.log1p(max(0, int(likes))) if likes is not None else 1.0, 4)

        rec = {
            "id": item["id"],
            "source": item.get("source"),
            "split": item.get("split", "train"),
            "path": str(path),
            "sha256": item.get("sha256"),
            "width": item.get("width"),
            "height": item.get("height"),
            "likes": likes,
            "likeWeight": like_weight,
            "usable": usable,
            "photoCount": len(photos),
            "textBlockCount": len(texts),
            "photoCoverage": photo_cov,
            "textAreaRate": text_area,
            "overlapPairs": overlap_pairs,
            "meanAbsRotation": mean_rot,
            "photos": photos,
            "texts": texts,
            "detectionDiagnostics": diagnostics,
        }
        records.append(rec)
        if usable:
            stats["usable"] += 1
            if rec["split"] in stats["bySplit"]:
                stats["bySplit"][rec["split"]] += 1

        if len(records)%50 == 0:
            print(f'Processed {len(records)}/{len(images)}; provisional usable={stats["usable"]}',flush=True)


    import sys
    if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
    from backend.real_plog_layout_split import assign
    split_audit = assign(records, images)
    usable_recs = [r for r in records if r["usable"]]
    stats['bySplit'] = {s:sum(r['split']==s for r in usable_recs) for s in ('train','val','test')}
    summary = {
        "totalProcessed": stats["total"],
        "usableCount": stats["usable"],
        "usableBySplit": stats["bySplit"],
        "medianPhotoCount": float(np.median([r["photoCount"] for r in usable_recs])) if usable_recs else 0.0,
        "medianTextBlocks": float(np.median([r["textBlockCount"] for r in usable_recs])) if usable_recs else 0.0,
        "medianPhotoCoverage": round(float(np.median([r["photoCoverage"] for r in usable_recs])), 4) if usable_recs else 0.0,
        "medianTextAreaRate": round(float(np.median([r["textAreaRate"] for r in usable_recs])), 4) if usable_recs else 0.0,
        "medianMeanAbsRotation": round(float(np.median([r["meanAbsRotation"] for r in usable_recs])), 2) if usable_recs else 0.0,
        "singleBoxOver072Rate": round(sum(any(p['area_ratio']>.72 for p in r['photos']) for r in records)/max(1,len(records)),6),
        "singleBoxOver072UsableRate": round(sum(any(p['area_ratio']>.72 for p in r['photos']) for r in usable_recs)/max(1,len(usable_recs)),6),
        "singlePhotoGiantRate": round(sum(r['photoCount']==1 and r['photoCoverage']>.72 for r in records)/max(1,len(records)),6),
        "extractionErrors": errors,
        "extractionSeconds":round(time.monotonic()-started,3),
        "workerCount":workers,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({"schemaVersion": 4, "extractionRevision":"step1.6", "confidenceDefinition":"FastSAM mask confidence combined with measured rectangularity, entropy and edge evidence; uncalibrated", "annotationStatus":"automatic_candidates_awaiting_visual_review", "summary": summary, "splitAudit":split_audit, "auditSampleIds":json.loads((OUT_DIR/'audit_sample_ids.json').read_text()), "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
    draw_audit_sheet(records, OUT_SHEET, count=24)
    print("Step 1 extraction complete:", json.dumps(summary, ensure_ascii=False))
    print("Saved JSON:", OUT_JSON)
    print("Saved visual audit sheet:", OUT_SHEET)


if __name__ == "__main__":
    main()
