"""V4.3 symbolic safety and bounded theme × carrier expansion. No learned weights."""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

CARRIER_MODES = ('auto', 'bare', 'sticky_note', 'receipt')
AUTO_CARRIERS = {
    'warm_paper': 'sticky_note', 'dark_chalkboard': 'sticky_note',
    'sunny_calendar': 'sticky_note', 'bw_editorial': 'receipt',
}
R_COM_SIZE = (256, 256)


def compute_r_com(image_path):
    """Mean RMS of horizontal/vertical Sobel gradients.

    Explicit units: 256×256 EXIF-correct RGB -> grayscale float32 in [0,1],
    Sobel ksize=3, scale=1, BORDER_REFLECT_101. Full-image complexity, not a
    prediction of semantics or a layout score. Albums average unique photos.
    """
    with Image.open(Path(image_path)) as source:
        rgb = np.asarray(ImageOps.exif_transpose(source).convert('RGB').resize(R_COM_SIZE))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3, borderType=cv2.BORDER_REFLECT_101)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3, borderType=cv2.BORDER_REFLECT_101)
    return float(np.sqrt((gx * gx + gy * gy) / 2.0).mean())


def expand_carrier_candidates(proposal, features, requested_carrier='auto'):
    """Keep up to four base themes, then spend remaining five-image budget.

    Four themes + two extra carriers would be six images. The hard cap of five
    takes precedence: only the two highest-probability eligible themes may be
    expanded, and only while budget remains. Manual single-theme requests stay
    single-theme; explicit carriers do not create duplicates to pad the count.
    Features are accepted for protocol stability; no complexity threshold is
    invented or used as a substitute for the certified critic.
    """
    if requested_carrier not in CARRIER_MODES:
        raise ValueError(f'carrierMode must be one of {CARRIER_MODES}')
    unique = {}
    for row in proposal:
        theme = row['theme']
        if theme not in unique or row['probability'] > unique[theme]['probability']:
            unique[theme] = dict(row)
    base = sorted(unique.values(), key=lambda row: -row['probability'])[:4]
    mode = 'bare' if requested_carrier == 'auto' else requested_carrier
    result = [dict(row, carrierMode=mode) for row in base]
    if requested_carrier == 'auto':
        eligible = [row for row in base if row['theme'] in AUTO_CARRIERS][:2]
        for row in eligible:
            if len(result) >= 5:
                break
            result.append(dict(row, carrierMode=AUTO_CARRIERS[row['theme']]))
    return result


def symbolic_guardrail_failures(report):
    """Fail closed on absent/non-finite values; every number comes from renderer."""
    def finite(key):
        value = report.get(key)
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    bounds = {
        'faceOcclusionRate': (0, 0), 'croppedFaceCount': (0, 0),
        'grayBorderCount': (0, 0), 'journalPhotoOverlapCount': (0, 0),
        'notePhotoOverlapCount': (0, 0), 'contrastPaperCount': (0, 0), 'minLowerDecileContrast': (7.0, math.inf),
        'minTextContrastRatio': (4.5, math.inf), 'recOverlapCount': (0, 0),
        'maxPhotoAspectRatio': (1, 2.2), 'minPhotoEdgePx': (150, math.inf),
    }
    failures = [key for key, (low, high) in bounds.items()
                if not finite(key) or not low <= report[key] <= high]
    if report.get('halfSentence') is not False:
        failures.append('halfSentence')
    if not isinstance(report.get('pageErrors'), list) or report['pageErrors']:
        failures.append('pageErrors')
    if report.get('skyBleedJournalPhotoOverlap') is True:
        failures.append('skyBleedJournalPhotoOverlap')
    return failures


def passes_symbolic_guardrails(report):
    return not symbolic_guardrail_failures(report)
