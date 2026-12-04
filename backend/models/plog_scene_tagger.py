"""Local shared ImageNet concept gate inputs."""
from functools import lru_cache
from pathlib import Path
import json
import time
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / 'public/models'
MEAN = np.array([.485, .456, .406], np.float32)
STD = np.array([.229, .224, .225], np.float32)

@lru_cache(maxsize=1)
def session():
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    return (ort.InferenceSession(str(MODELS / 'scene_tagger_mnv3.onnx'), sess_options=options,
                                 providers=['CPUExecutionProvider']),
            json.loads((MODELS / 'scene_tagger_labels.json').read_text()))

@lru_cache(maxsize=96)
def _tag_photo(path, modified):
    started = time.perf_counter()
    engine, labels = session()
    with Image.open(path) as source:
        image = source.convert('RGB')
        scale = 256 / min(image.size)
        image = image.resize(tuple(round(n * scale) for n in image.size), Image.Resampling.BILINEAR)
        x, y = ((n - 224) // 2 for n in image.size)
        pixels = np.asarray(image.crop((x, y, x + 224, y + 224)), np.float32) / 255
    batch = ((pixels - MEAN) / STD).transpose(2, 0, 1)[None].copy()
    logits = engine.run(['logits'], {'image': batch})[0][0]
    probability = np.exp(logits - logits.max())
    probability /= probability.sum()
    indices = np.argsort(probability)[-5:][::-1]
    return {'top':[{'label':labels[i], 'probability':float(probability[i])} for i in indices],
            'ms':(time.perf_counter()-started)*1000}

def tag_photo(path):
    if not (MODELS / 'scene_tagger_mnv3.onnx').is_file():
        return {'top':[], 'ms':0}
    return _tag_photo(str(path), Path(path).stat().st_mtime_ns)
