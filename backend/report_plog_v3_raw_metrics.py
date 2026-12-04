"""Expose raw, legacy score-calibrated, and preference-mapped test metrics.

No selection, calibration fitting or parameter updates happen here.
"""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np,torch
from scipy.special import expit
from backend.train_plog_v2 import evaluate,correlations
from backend.models.plog_aesthetic_scorer import ScrapbookAestheticLayoutNet
p=ROOT/'results/plog_candidate_training_v21';rows=json.loads((p/'manifest.json').read_text())['candidates'];data=dict(np.load(p/'tensors.npz'));data['rejected']=np.array([r['rejected'] for r in rows],np.float32);ids=np.array([i for i,r in enumerate(rows) if r['split']=='test']);pairs=data['pairs'][np.isin(data['pairs'][:,0],ids)];device=torch.device('mps' if torch.backends.mps.is_available() else 'cpu');torch.set_num_threads(3)
c=torch.load(ROOT/'checkpoints/plog_style_layout_net.pt',weights_only=True,map_location='cpu');m=ScrapbookAestheticLayoutNet(version=c['feature_version'],pretrained=False).to(device);m.load_state_dict(c['model_state_dict']);m.eval();result,raw=evaluate(m,data,ids,pairs,rows,device);safe=np.array([rows[i]['negative'] is None and not rows[i]['rejected'] and rows[i]['maxProtectedRegionOcclusion']==0 for i in ids]);t=c['preference_calibration'];relative=100*expit((raw-t['center'])/(t['sigma']*t['T_cal']));target=data['objective'][ids]
r=json.loads((ROOT/'results/plog_training_report.json').read_text());r['rawCriticHead']=result['critic_head'];r.setdefault('scoreCalibratedCriticHead',r['critic_head']);r['critic_head']=r['rawCriticHead'];r['test']['critic_head']=r['rawCriticHead'];r['acceptance']['safePearsonAtLeast055']=r['rawCriticHead']['safeCandidates']['pearson']>=.55;r['relativePreferenceHead']={**correlations(relative,target),'safeCandidates':correlations(relative[safe],target[safe])};r['criticMetricDefinition']='critic_head is untransformed network output. scoreCalibratedCriticHead is the clipped affine objective estimate; relativePreferenceHead is the nonlinear temperature-scaled preference for live ranking. Acceptance uses raw output.'
(ROOT/'results/plog_training_report.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({'rawCriticHead':r['rawCriticHead'],'relativePreferenceHead':r['relativePreferenceHead']},indent=2))
