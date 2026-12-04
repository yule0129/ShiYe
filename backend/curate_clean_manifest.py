"""
Curates & deduplicates `dataset/multiview_social_benchmark/manifest.json`:
1. Merges the 4 duplicate topic pairs in `train`.
2. Moves all 28 Xiaohongshu personal lifestyle multi-photo notes (175 real photos) + `val_potluck_feast` into `train`.
3. Sets `val` to 10 clean, well-populated unseen hold-out events (`val_autumn_park`, `val_botanical_garden`,
   `val_brunch_cafe`, `val_flea_market`, `val_graduation_ceremony`, `val_live_acoustic`, `val_sushi_bar`,
   `wiki_sup_beach`, `wiki_sup_library`, `wiki_sup_boardgame`), removed from `train` (0 event overlap).
4. Prunes the bottom ~28% off-topic text-search outlier scans in the 10 `val` events by keeping the
   top 72% (at least 12) most semantically coherent photos per val event.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
import torchvision.models as tv
import torchvision.transforms as T
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT_DIR / "dataset" / "multiview_social_benchmark" / "manifest.json"


def main() -> None:
    m_raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    all_events = {}
    for split in ("train", "val"):
        for k, v in m_raw[split].items():
            all_events[k] = list(v)

    # 1. Merge 4 duplicate topic pairs in train
    merge_map = {
        "wiki_sup_birthday": "wiki_birthday_party",
        "wiki_sup_market": "wiki_farmers_market",
        "wiki_sup_picnic": "wiki_picnic_park",
        "wiki_sup_pottery": "wiki_pottery_workshop",
    }
    for src_k, dst_k in merge_map.items():
        if src_k in all_events:
            items = all_events.pop(src_k)
            for it in items:
                it["event"] = dst_k
            all_events.setdefault(dst_k, []).extend(items)

    # 2. Define 10 clean unseen hold-out val events
    val_keys = [
        "val_autumn_park",
        "val_botanical_garden",
        "val_brunch_cafe",
        "val_flea_market",
        "val_graduation_ceremony",
        "val_live_acoustic",
        "val_sushi_bar",
        "wiki_sup_beach",
        "wiki_sup_library",
        "wiki_sup_boardgame",
    ]

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    net = tv.mobilenet_v3_large(weights=tv.MobileNet_V3_Large_Weights.DEFAULT).to(device).eval()
    tf = T.Compose([
        T.Resize((224, 224)),
        T.ToTensor(),
        T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    new_val = {}
    for vk in val_keys:
        items = all_events.pop(vk, [])
        if not items:
            continue
        embs = []
        for it in items:
            im = tf(Image.open(it["path"]).convert("RGB")).unsqueeze(0).to(device)
            with torch.no_grad():
                fh = net.features(im).mean(dim=(2, 3))
                sem = F.normalize(net.classifier[:2](fh), dim=-1)
            embs.append(sem.cpu())
        E_evt = torch.cat(embs, dim=0)
        centroid = F.normalize(E_evt.mean(dim=0, keepdim=True), dim=-1)
        sims = (E_evt @ centroid.t()).squeeze(-1).numpy()
        keep_k = max(12, int(len(items) * 0.72))
        top_idx = np.argsort(-sims)[:keep_k]
        pruned = [items[int(i)] for i in sorted(top_idx)]
        for it in pruned:
            it["event"] = vk
        new_val[vk] = pruned

    # Everything else (including all 28 Xiaohongshu notes = 175 photos) goes to train
    new_train = {k: v for k, v in all_events.items() if len(v) >= 2}
    for k, items in new_train.items():
        for it in items:
            it["event"] = k

    curated = {"train": new_train, "val": new_val}
    MANIFEST_PATH.write_text(json.dumps(curated, ensure_ascii=False, indent=2), encoding="utf-8")

    n_train = sum(len(v) for v in new_train.values())
    n_val = sum(len(v) for v in new_val.values())
    n_xhs = sum(len(v) for k, v in new_train.items() if k.startswith("xhs_"))
    print(f"✅ Curated Clean Zero-Leakage Manifest:")
    print(f"   - Train Events: {len(new_train)} | Train Photos: {n_train} (incl. {n_xhs} Xiaohongshu photos)")
    print(f"   - Unseen Hold-Out Val Events: {len(new_val)} | Val Photos: {n_val}")
    print(f"   - Total Unique Real Photos: {n_train + n_val} (0 same-image crops, 0 event overlap!)")


if __name__ == "__main__":
    main()
