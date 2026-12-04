"""Multi-archetype Xiaohongshu Plog layout specs and theme-aware probabilistic router.

Replaces single-formula brick packing with 6 genuinely distinct, real-scrapbook
composition archetypes sampled via temperature-scaled Softmax with anti-repetition
memory, then ranked by the certified ScrapbookAestheticLayoutNet critic.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class PhotoSlotSpec:
    """Normalized [0, 1] slot on a 3:4 (720x960) scrapbook canvas."""
    x: float
    y: float
    w: float
    h: float
    rotation: float
    role: str = "support"  # hero | support | detail | cutout
    frame_style: str = "clean"  # bleed | clean | polaroid | torn | stamp | film | cutout
    z_index: int = 1


@dataclass(frozen=True)
class TextSlotSpec:
    """Normalized [0, 1] text pocket; strictly 1-2 short notes + tilted asides + 1 vertical stamp."""
    x: float
    y: float
    w: float
    h: float
    kind: str  # title | date | note | aside | vertical_aside
    rotation: float = 0.0
    vertical: bool = False
    max_chars: int = 24
    max_lines: int = 3
    font_size: int = 15


@dataclass(frozen=True)
class ArchetypeSpec:
    id: str
    name_zh: str
    description: str
    min_photos: int
    max_photos: int
    has_bg_mat: Optional[str]  # None | torn_paper | notebook | film_strip
    photo_slots: Tuple[PhotoSlotSpec, ...]
    text_slots: Tuple[TextSlotSpec, ...]
    sticker_anchors: Tuple[Tuple[float, float, str], ...]  # (nx, ny, motif_category)
    # Base theme affinity priors: (dark_night, food_market, gathering_campus, quiet_cafe, portrait_cutout)
    theme_priors: Dict[str, float] = field(default_factory=dict)


ARCHETYPES: Dict[str, ArchetypeSpec] = {
    "full_bleed_cinema": ArchetypeSpec(
        id="full_bleed_cinema",
        name_zh="满版电影出血",
        description="大主图满血铺底 + 顶部轻压暗写艺术大字 + 右下角斜叠2-3张小图，极简高级电影感",
        min_photos=2,
        max_photos=6,
        has_bg_mat=None,
        photo_slots=(
            PhotoSlotSpec(0.00, 0.00, 1.00, 0.72, 0.0, role="hero", frame_style="bleed", z_index=1),
            PhotoSlotSpec(0.50, 0.56, 0.44, 0.28, -7.5, role="support", frame_style="polaroid", z_index=3),
            PhotoSlotSpec(0.08, 0.64, 0.40, 0.25, 6.5, role="detail", frame_style="clean", z_index=2),
            PhotoSlotSpec(0.46, 0.74, 0.36, 0.21, 9.0, role="support", frame_style="torn", z_index=4),
        ),
        text_slots=(
            TextSlotSpec(0.06, 0.04, 0.78, 0.08, kind="title", rotation=-1.5, max_chars=12, max_lines=1, font_size=48),
            TextSlotSpec(0.06, 0.12, 0.68, 0.04, kind="date", rotation=0.0, max_chars=28, max_lines=1, font_size=26),
            TextSlotSpec(0.07, 0.89, 0.42, 0.08, kind="note", rotation=-1.8, max_chars=24, max_lines=2, font_size=15),
            TextSlotSpec(0.92, 0.22, 0.05, 0.28, kind="vertical_aside", vertical=True, max_chars=8, max_lines=8, font_size=16),
            TextSlotSpec(0.56, 0.48, 0.26, 0.05, kind="aside", rotation=-8.0, max_chars=6, max_lines=1, font_size=22),
        ),
        sticker_anchors=((0.85, 0.08, "sparkle"), (0.48, 0.58, "tape"), (0.86, 0.86, "curl")),
        theme_priors={"dark_night": 1.6, "quiet_cafe": 1.3, "food_market": 0.7, "gathering_campus": 0.8, "portrait_cutout": 0.9},
    ),
    "torn_paper_collage": ArchetypeSpec(
        id="torn_paper_collage",
        name_zh="撕纸便签拼贴",
        description="斜铺大撕纸底托 + 4-5张大倾角压角叠拼 + 仅2块紧凑短碎碎念，经典小红书手工拼贴",
        min_photos=3,
        max_photos=8,
        has_bg_mat="torn_paper",
        photo_slots=(
            PhotoSlotSpec(0.06, 0.16, 0.58, 0.36, -6.5, role="hero", frame_style="clean", z_index=2),
            PhotoSlotSpec(0.48, 0.22, 0.46, 0.30, 8.5, role="support", frame_style="torn", z_index=3),
            PhotoSlotSpec(0.10, 0.46, 0.48, 0.32, 7.0, role="support", frame_style="polaroid", z_index=4),
            PhotoSlotSpec(0.48, 0.52, 0.44, 0.29, -9.5, role="detail", frame_style="stamp", z_index=5),
            PhotoSlotSpec(0.28, 0.72, 0.42, 0.22, 4.5, role="cutout", frame_style="cutout", z_index=6),
        ),
        text_slots=(
            TextSlotSpec(0.06, 0.03, 0.65, 0.08, kind="title", rotation=-2.0, max_chars=12, max_lines=1, font_size=46),
            TextSlotSpec(0.07, 0.10, 0.62, 0.04, kind="date", rotation=0.0, max_chars=28, max_lines=1, font_size=24),
            TextSlotSpec(0.06, 0.80, 0.28, 0.14, kind="note", rotation=-2.5, max_chars=26, max_lines=3, font_size=14),
            TextSlotSpec(0.70, 0.81, 0.25, 0.13, kind="note", rotation=2.2, max_chars=24, max_lines=3, font_size=14),
            TextSlotSpec(0.92, 0.12, 0.05, 0.26, kind="vertical_aside", vertical=True, max_chars=8, max_lines=8, font_size=16),
            TextSlotSpec(0.62, 0.14, 0.24, 0.05, kind="aside", rotation=7.5, max_chars=6, max_lines=1, font_size=22),
        ),
        sticker_anchors=((0.34, 0.16, "tape"), (0.76, 0.50, "tape"), (0.14, 0.76, "flower"), (0.82, 0.06, "star")),
        theme_priors={"dark_night": 0.7, "quiet_cafe": 1.1, "food_market": 1.4, "gathering_campus": 1.5, "portrait_cutout": 1.2},
    ),
    "film_strip_polaroid": ArchetypeSpec(
        id="film_strip_polaroid",
        name_zh="胶片连拍拍立得",
        description="左侧垂直3格胶片连拍条 + 右侧大尺寸宽底拍立得手写 + 破框小贴片，复古叙事感拉满",
        min_photos=3,
        max_photos=6,
        has_bg_mat="film_strip",
        photo_slots=(
            PhotoSlotSpec(0.36, 0.17, 0.58, 0.44, 5.5, role="hero", frame_style="polaroid", z_index=4),
            PhotoSlotSpec(0.06, 0.18, 0.28, 0.21, -2.5, role="support", frame_style="film", z_index=2),
            PhotoSlotSpec(0.06, 0.41, 0.28, 0.21, -2.5, role="detail", frame_style="film", z_index=2),
            PhotoSlotSpec(0.06, 0.64, 0.28, 0.21, -2.5, role="support", frame_style="film", z_index=2),
            PhotoSlotSpec(0.46, 0.58, 0.46, 0.30, -8.0, role="cutout", frame_style="clean", z_index=5),
        ),
        text_slots=(
            TextSlotSpec(0.06, 0.03, 0.70, 0.08, kind="title", rotation=0.0, max_chars=12, max_lines=1, font_size=44),
            TextSlotSpec(0.06, 0.10, 0.64, 0.04, kind="date", rotation=0.0, max_chars=28, max_lines=1, font_size=24),
            TextSlotSpec(0.07, 0.87, 0.36, 0.09, kind="note", rotation=1.5, max_chars=24, max_lines=2, font_size=14),
            TextSlotSpec(0.56, 0.89, 0.36, 0.07, kind="aside", rotation=-5.5, max_chars=10, max_lines=1, font_size=20),
            TextSlotSpec(0.92, 0.62, 0.05, 0.24, kind="vertical_aside", vertical=True, max_chars=8, max_lines=8, font_size=15),
        ),
        sticker_anchors=((0.62, 0.16, "tape"), (0.35, 0.56, "sparkle"), (0.86, 0.09, "heart")),
        theme_priors={"dark_night": 1.5, "quiet_cafe": 1.2, "food_market": 1.1, "gathering_campus": 1.0, "portrait_cutout": 0.9},
    ),
    "cutout_popout_burst": ArchetypeSpec(
        id="cutout_popout_burst",
        name_zh="主体破框放射",
        description="3-4张背景照片密铺打底 + 中心超大白边立体抠图/圆角主图破框压缝，多巴胺爆款视觉",
        min_photos=3,
        max_photos=8,
        has_bg_mat=None,
        photo_slots=(
            PhotoSlotSpec(0.24, 0.25, 0.54, 0.44, -4.5, role="hero", frame_style="cutout", z_index=6),
            PhotoSlotSpec(0.04, 0.16, 0.44, 0.30, -9.0, role="support", frame_style="clean", z_index=2),
            PhotoSlotSpec(0.52, 0.15, 0.44, 0.28, 8.0, role="support", frame_style="stamp", z_index=2),
            PhotoSlotSpec(0.05, 0.54, 0.44, 0.29, 7.5, role="detail", frame_style="polaroid", z_index=3),
            PhotoSlotSpec(0.52, 0.56, 0.44, 0.30, -7.0, role="support", frame_style="torn", z_index=3),
        ),
        text_slots=(
            TextSlotSpec(0.08, 0.03, 0.72, 0.08, kind="title", rotation=-2.5, max_chars=12, max_lines=1, font_size=48),
            TextSlotSpec(0.10, 0.10, 0.62, 0.04, kind="date", rotation=0.0, max_chars=26, max_lines=1, font_size=24),
            TextSlotSpec(0.07, 0.86, 0.38, 0.10, kind="note", rotation=-2.0, max_chars=24, max_lines=2, font_size=14),
            TextSlotSpec(0.52, 0.87, 0.38, 0.09, kind="note", rotation=2.5, max_chars=22, max_lines=2, font_size=14),
            TextSlotSpec(0.76, 0.44, 0.22, 0.05, kind="aside", rotation=9.5, max_chars=6, max_lines=1, font_size=22),
            TextSlotSpec(0.04, 0.45, 0.20, 0.05, kind="aside", rotation=-9.0, max_chars=6, max_lines=1, font_size=22),
        ),
        sticker_anchors=((0.84, 0.07, "star"), (0.18, 0.24, "flower"), (0.80, 0.78, "heart"), (0.46, 0.72, "curl")),
        theme_priors={"dark_night": 0.6, "quiet_cafe": 0.7, "food_market": 1.3, "gathering_campus": 1.5, "portrait_cutout": 1.8},
    ),
    "diagonal_story_diptych": ArchetypeSpec(
        id="diagonal_story_diptych",
        name_zh="对角双联叙事",
        description="左上与右下两大图形成强烈对角线张力，右上与左下自然留出呼吸口袋写短句与竖排日期",
        min_photos=2,
        max_photos=6,
        has_bg_mat=None,
        photo_slots=(
            PhotoSlotSpec(0.05, 0.16, 0.58, 0.38, -5.5, role="hero", frame_style="clean", z_index=3),
            PhotoSlotSpec(0.38, 0.48, 0.57, 0.38, 6.0, role="support", frame_style="polaroid", z_index=4),
            PhotoSlotSpec(0.54, 0.30, 0.38, 0.24, -10.5, role="detail", frame_style="torn", z_index=5),
            PhotoSlotSpec(0.10, 0.56, 0.34, 0.24, 9.0, role="cutout", frame_style="stamp", z_index=2),
        ),
        text_slots=(
            TextSlotSpec(0.06, 0.03, 0.68, 0.08, kind="title", rotation=0.0, max_chars=12, max_lines=1, font_size=46),
            TextSlotSpec(0.06, 0.10, 0.58, 0.04, kind="date", rotation=0.0, max_chars=26, max_lines=1, font_size=24),
            TextSlotSpec(0.66, 0.16, 0.28, 0.13, kind="note", rotation=2.8, max_chars=24, max_lines=3, font_size=14),
            TextSlotSpec(0.07, 0.82, 0.30, 0.12, kind="note", rotation=-2.2, max_chars=24, max_lines=3, font_size=14),
            TextSlotSpec(0.92, 0.06, 0.05, 0.26, kind="vertical_aside", vertical=True, max_chars=8, max_lines=8, font_size=16),
            TextSlotSpec(0.40, 0.87, 0.28, 0.05, kind="aside", rotation=-6.5, max_chars=7, max_lines=1, font_size=22),
        ),
        sticker_anchors=((0.32, 0.15, "tape"), (0.64, 0.48, "tape"), (0.48, 0.44, "arrow"), (0.86, 0.88, "sparkle")),
        theme_priors={"dark_night": 1.1, "quiet_cafe": 1.5, "food_market": 1.0, "gathering_campus": 1.1, "portrait_cutout": 1.0},
    ),
    "open_notebook_journal": ArchetypeSpec(
        id="open_notebook_journal",
        name_zh="翻开手账本",
        description="模拟真实横线/网格线圈本页面，左侧斜贴照片压过纸边，右侧手写短日记配彩绘贴纸",
        min_photos=2,
        max_photos=6,
        has_bg_mat="notebook",
        photo_slots=(
            PhotoSlotSpec(0.08, 0.18, 0.50, 0.36, -6.0, role="hero", frame_style="polaroid", z_index=3),
            PhotoSlotSpec(0.46, 0.44, 0.48, 0.32, 7.5, role="support", frame_style="clean", z_index=4),
            PhotoSlotSpec(0.10, 0.54, 0.42, 0.28, 5.5, role="detail", frame_style="torn", z_index=2),
            PhotoSlotSpec(0.58, 0.16, 0.34, 0.22, -9.0, role="cutout", frame_style="stamp", z_index=5),
        ),
        text_slots=(
            TextSlotSpec(0.09, 0.04, 0.66, 0.08, kind="title", rotation=-1.2, max_chars=12, max_lines=1, font_size=44),
            TextSlotSpec(0.09, 0.11, 0.56, 0.04, kind="date", rotation=0.0, max_chars=26, max_lines=1, font_size=24),
            TextSlotSpec(0.56, 0.78, 0.36, 0.14, kind="note", rotation=1.5, max_chars=28, max_lines=3, font_size=14),
            TextSlotSpec(0.10, 0.84, 0.40, 0.10, kind="note", rotation=-1.8, max_chars=24, max_lines=2, font_size=14),
            TextSlotSpec(0.92, 0.42, 0.05, 0.26, kind="vertical_aside", vertical=True, max_chars=8, max_lines=8, font_size=15),
        ),
        sticker_anchors=((0.30, 0.18, "tape"), (0.72, 0.43, "tape"), (0.86, 0.12, "flower"), (0.48, 0.84, "curl")),
        theme_priors={"dark_night": 0.6, "quiet_cafe": 1.6, "food_market": 1.2, "gathering_campus": 1.2, "portrait_cutout": 1.0},
    ),
}


def detect_theme(photos: Sequence[Any], scene_text: str = "", has_valid_cutout: bool = False) -> str:
    """Infer high-level visual theme from photo statistics and scene cues."""
    text = scene_text or ""
    mean_b = sum(getattr(p, "brightness", 0.55) for p in photos) / max(1, len(photos))
    members = len({getattr(p, "member", "") for p in photos if getattr(p, "member", "")})
    if mean_b < 0.40 or any(k in text for k in ("夜", "暗", "演出", "舞台", "爵士", "灯")):
        return "dark_night"
    if has_valid_cutout and len(photos) >= 4:
        return "portrait_cutout"
    if any(k in text for k in ("咖啡", "书店", "雨", "安静", "展厅", "画展")):
        return "quiet_cafe"
    if any(k in text for k in ("美食", "夜市", "早午餐", "探店", "甜品", "市集")):
        return "food_market"
    if members >= 2:
        return "gathering_campus"
    return "quiet_cafe"


class ThemeArchetypeRouter:
    """Temperature-scaled Softmax router with anti-repetition decay.

    Guarantees diverse, theme-appropriate scrapbook structures on every run or
    '换一版排版' click without collapsing into a single layout formula.
    """

    def __init__(self, temperature: float = 0.75, repeat_penalty: float = 1.4):
        self.temperature = max(0.15, temperature)
        self.repeat_penalty = repeat_penalty

    def distribution(
        self,
        photos: Sequence[Any],
        style: str,
        scene_text: str = "",
        has_valid_cutout: bool = False,
        recent_archetypes: Sequence[str] = (),
    ) -> Dict[str, float]:
        theme = detect_theme(photos, scene_text, has_valid_cutout)
        n = len(photos)
        style_bonus = {
            "denim_cloud": {"torn_paper_collage": 0.35, "cutout_popout_burst": 0.35, "diagonal_story_diptych": 0.2},
            "kraft_torn": {"torn_paper_collage": 0.5, "open_notebook_journal": 0.55},
            "editorial_magazine": {"full_bleed_cinema": 0.65, "diagonal_story_diptych": 0.45},
            "film_polaroid": {"film_strip_polaroid": 0.70, "full_bleed_cinema": 0.35},
            "dopamine_collage": {"cutout_popout_burst": 0.65, "torn_paper_collage": 0.35},
        }.get(style, {})

        logits: Dict[str, float] = {}
        for aid, spec in ARCHETYPES.items():
            score = spec.theme_priors.get(theme, 1.0) + style_bonus.get(aid, 0.0)
            if n < spec.min_photos:
                score -= 2.0
            if aid == "cutout_popout_burst" and not has_valid_cutout:
                score -= 0.45
            # Anti-repetition penalty for recently shown archetypes
            recent_hits = sum(1 for r in recent_archetypes if r == aid)
            score -= recent_hits * self.repeat_penalty
            logits[aid] = score / self.temperature

        peak = max(logits.values())
        exps = {k: math.exp(v - peak) for k, v in logits.items()}
        total = sum(exps.values())
        return {k: v / total for k, v in exps.items()}

    def sample(
        self,
        photos: Sequence[Any],
        style: str,
        k: int = 3,
        seed: int = 17,
        scene_text: str = "",
        has_valid_cutout: bool = False,
        recent_archetypes: Sequence[str] = (),
    ) -> List[ArchetypeSpec]:
        """Sample k distinct archetypes without replacement via weighted probabilities."""
        probs = self.distribution(photos, style, scene_text, has_valid_cutout, recent_archetypes)
        rng = random.Random(seed)
        pool = list(probs.keys())
        weights = [probs[a] for a in pool]
        chosen: List[ArchetypeSpec] = []
        for _ in range(min(k, len(pool))):
            total = sum(weights)
            r = rng.uniform(0, total)
            acc = 0.0
            picked_idx = len(pool) - 1
            for idx, w in enumerate(weights):
                acc += w
                if acc >= r:
                    picked_idx = idx
                    break
            aid = pool.pop(picked_idx)
            weights.pop(picked_idx)
            chosen.append(ARCHETYPES[aid])
        return chosen
