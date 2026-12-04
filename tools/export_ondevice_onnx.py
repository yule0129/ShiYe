"""Read-only sealed-model export with real-page numerical reference tensors."""
import sys,json,time,hashlib,shutil
from pathlib import Path
import numpy as np
import torch,onnx,onnxruntime as ort
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.models.plog_v4_brain import load_brain,page_tensor,VISUAL_SIZE
OUT=ROOT/'results/v6_ondevice';ASSETS=ROOT/'public/models'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
 OUT.mkdir(parents=True,exist_ok=True);ASSETS.mkdir(parents=True,exist_ok=True)
 sealed=json.loads((OUT/'sealed_before.json').read_text());assert all(sha(ROOT/p)==h for p,h in sealed.items())
 torch.set_num_threads(1);_,critic=load_brain();model=critic.eval()
 reports=json.loads((ROOT/'results/plog_v4/plan_b_ablation/ablation_report.json').read_text())
 paths=list(dict.fromkeys(c['report']['output'] for a in reports['albums'] for c in a['arms']['PlanB']['candidates']))[:12];assert len(paths)>=10
 export=ASSETS/'plog_v4_critic.onnx';sample=page_tensor(paths[0])[None]
 torch.onnx.export(model,sample,str(export),input_names=['image'],output_names=['raw'],opset_version=17,do_constant_folding=True)
 onnx.checker.check_model(onnx.load(export));shutil.copyfile(ROOT/'checkpoints/face_detection_yunet_2023mar.onnx',ASSETS/'face_detection_yunet_2023mar.onnx')
 options=ort.SessionOptions();options.intra_op_num_threads=1;session=ort.InferenceSession(str(export),sess_options=options,providers=['CPUExecutionProvider'])
 directory=OUT/'parity_samples';directory.mkdir(exist_ok=True);rows=[]
 for index,path in enumerate(paths):
  value=page_tensor(path)[None];start=time.perf_counter()
  with torch.inference_mode():raw=model(value);score=critic.score(raw)
  torch_ms=(time.perf_counter()-start)*1000;start=time.perf_counter();outputs=session.run(None,{'image':value.numpy()});ort_ms=(time.perf_counter()-start)*1000
  difference=float(np.max(np.abs(raw.numpy()-outputs[0])));assert difference<1e-4,difference
  calibrated=100/(1+np.exp(-(outputs[0]-float(critic.center))/max(.001,float(critic.scale*critic.temperature))))
  name=f'{index:02d}';shutil.copyfile(path,directory/f'{name}.png');value.numpy().tofile(directory/f'{name}.f32')
  rows.append({'id':name,'image':str(directory/f'{name}.png'),'tensor':str(directory/f'{name}.f32'),'torchRaw':raw.tolist(),'torchScore':score.tolist(),'pythonOnnxRaw':outputs[0].tolist(),'pythonOnnxScore':calibrated.tolist(),'calibratedScoreAbsDiff':float(np.max(np.abs(score.numpy()-calibrated))),'maxAbsDiff':difference,'torchMs':torch_ms,'pythonOnnxMs':ort_ms})
 report={'inputShape':[1,3,VISUAL_SIZE[1],VISUAL_SIZE[0]],'outputShapes':{'raw':[1]},'comparisonScope':'original forward head (raw preference logit); calibrated 0–100 mapping is reported separately','preprocessing':{'resize':'Pillow RGB Lanczos, full page, no crop','mean':[.485,.456,.406],'std':[.229,.224,.225]},'models':{p.name:{'bytes':p.stat().st_size,'sizeMB':p.stat().st_size/1048576,'sha256':sha(p)} for p in ASSETS.glob('*.onnx')},'samples':rows,'pythonMaxAbsDiff':max(r['maxAbsDiff'] for r in rows),'browserParity':'pending','sealedFilesUnchanged':all(sha(ROOT/p)==h for p,h in sealed.items())}
 (ASSETS/'critic_config.json').write_text(json.dumps({'inputShape':report['inputShape'],'mean':[.485,.456,.406],'std':[.229,.224,.225],'center':float(critic.center),'denominator':float((critic.scale*critic.temperature).clamp_min(.001)),'scoreMapping':'100*sigmoid((raw-center)/denominator)'},indent=2))
 (OUT/'onnx_parity_report.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='samples'},indent=2))
if __name__=='__main__':main()
