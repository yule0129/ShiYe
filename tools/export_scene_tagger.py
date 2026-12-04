"""Export the standard ImageNet MobileNetV3-Small and measure raw-logit parity."""
import json
from pathlib import Path
import numpy as np
import onnx
import onnxruntime as ort
from PIL import Image, ImageOps
import torch
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'results/v6_visual_ai'
MODEL = ROOT / 'public/models/scene_tagger_mnv3.onnx'
MEAN = np.array([.485, .456, .406], np.float32)
STD = np.array([.229, .224, .225], np.float32)

def tensor(image):
    image = ImageOps.exif_transpose(image).convert('RGB')
    scale = 256 / min(image.size)
    image = image.resize(tuple(round(n * scale) for n in image.size), Image.Resampling.BILINEAR)
    x, y = ((n - 224) // 2 for n in image.size)
    pixels = np.asarray(image.crop((x, y, x + 224, y + 224)), np.float32) / 255
    return ((pixels - MEAN) / STD).transpose(2, 0, 1)[None].copy()

def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1
    model = mobilenet_v3_small(weights=weights).eval()
    tmp = MODEL.with_suffix('.tmp')
    torch.onnx.export(model, torch.zeros(1, 3, 224, 224), str(tmp), opset_version=17,
                      input_names=['image'], output_names=['logits'], do_constant_folding=True)
    onnx.checker.check_model(str(tmp))
    tmp.replace(MODEL)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    ort_model = ort.InferenceSession(str(MODEL), sess_options=options, providers=['CPUExecutionProvider'])
    samples = []
    for path in sorted((ROOT / 'public/photos').glob('*.jpg')):
        with Image.open(path) as im:
            batch = tensor(im)
        with torch.inference_mode():
            expected = model(torch.from_numpy(batch)).numpy()[0]
        actual = ort_model.run(['logits'], {'image': batch})[0][0]
        tensor_path = OUTPUT / (path.stem + '.f32')
        batch.tofile(tensor_path)
        samples.append({'photo': str(path.relative_to(ROOT)), 'tensor': str(tensor_path.relative_to(ROOT)),
                        'torch': expected.tolist(), 'onnx': actual.tolist(),
                        'maxAbsDiff': float(np.abs(expected - actual).max())})
    maximum = max(sample['maxAbsDiff'] for sample in samples)
    assert maximum < 1e-4, maximum
    (MODEL.parent / 'scene_tagger_labels.json').write_text(json.dumps(weights.meta['categories']))
    (OUTPUT / 'scene_python_parity.json').write_text(json.dumps({
        'bytes': MODEL.stat().st_size, 'torchVsOnnxMaxAbsDiff': maximum, 'samples': samples}))
    print(MODEL.stat().st_size, maximum)

if __name__ == '__main__':
    main()
