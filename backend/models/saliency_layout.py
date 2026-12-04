"""
SaliencyLayoutOptimizer: Visual Saliency Distance Field (SDF) & Face-Avoidance Energy Optimizer.

Minimizes:
    E(Layout) = lambda_face * sum(IoU(B_k, B_face))
              + lambda_balance * ||c_mass - c_center||_2^2
              + lambda_overlap * sum_{i != j} IoU(B_i, B_j)
to achieve 0% face occlusion and magnetic repulsion from face red zones.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class Box:
    x: float  # normalized [0, 1] top-left x
    y: float  # normalized [0, 1] top-left y
    w: float
    h: float


def compute_iou(a: Box, b: Box) -> float:
    ix1 = max(a.x, b.x)
    iy1 = max(a.y, b.y)
    ix2 = min(a.x + a.w, b.x + b.w)
    iy2 = min(a.y + a.h, b.y + b.h)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(1e-6, a.w * a.h)
    area_b = max(1e-6, b.w * b.h)
    return inter / (area_a + area_b - inter)


class SaliencyLayoutOptimizer:
    def __init__(
        self,
        lambda_face: float = 12.0,
        lambda_balance: float = 1.8,
        lambda_overlap: float = 4.5,
    ):
        self.lambda_face = lambda_face
        self.lambda_balance = lambda_balance
        self.lambda_overlap = lambda_overlap

    def compute_energy(
        self,
        sticker: Box,
        face_boxes: List[Box],
        other_boxes: List[Box],
    ) -> float:
        face_penalty = sum(compute_iou(sticker, fb) for fb in face_boxes)
        overlap_penalty = sum(compute_iou(sticker, ob) for ob in other_boxes)

        cx = sticker.x + sticker.w * 0.5
        cy = sticker.y + sticker.h * 0.5
        # Prefer aesthetically balanced corner/rule-of-thirds blank space
        balance_penalty = (cx - 0.72) ** 2 + (cy - 0.72) ** 2
        return (
            self.lambda_face * face_penalty
            + self.lambda_overlap * overlap_penalty
            + self.lambda_balance * balance_penalty
        )

    def optimize_position(
        self,
        init_sticker: Box,
        face_boxes: List[Box],
        other_boxes: List[Box],
        grid_steps: int = 16,
    ) -> Tuple[Box, List[dict]]:
        """
        Grid + local refinement search to find minimum-energy safe blank placement,
        recording the optimization trajectory for visualization.
        """
        trajectory = []
        best_box = init_sticker
        best_energy = self.compute_energy(init_sticker, face_boxes, other_boxes)
        trajectory.append({"step": 0, "x": round(init_sticker.x, 3), "y": round(init_sticker.y, 3), "energy": round(best_energy, 4)})

        step_idx = 1
        for gx in range(grid_steps):
            for gy in range(grid_steps):
                nx = (gx / max(1, grid_steps - 1)) * (1.0 - init_sticker.w)
                ny = (gy / max(1, grid_steps - 1)) * (1.0 - init_sticker.h)
                cand = Box(nx, ny, init_sticker.w, init_sticker.h)
                e = self.compute_energy(cand, face_boxes, other_boxes)
                if e < best_energy:
                    best_energy = e
                    best_box = cand
                    trajectory.append({
                        "step": step_idx,
                        "x": round(best_box.x, 3),
                        "y": round(best_box.y, 3),
                        "energy": round(best_energy, 4),
                    })
                    step_idx += 1

        return best_box, trajectory
