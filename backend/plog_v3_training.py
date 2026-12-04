"""Thirty-epoch curriculum with event-isolated calibration and paired evidence gate."""
import copy,json,hashlib,time,collections
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from backend.train_plog_v2 import ROOT,batch,supervised,evaluate,correlations
from backend.models.plog_aesthetic_scorer import ScrapbookAestheticLayoutNet,VISUAL_SIZE,FEATURE_VERSION,SCORE_MAXIMA
from backend.models.plog_certification import schedule,certify,calibrate

def main():
 start=time.perf_counter();out=ROOT/'results/plog_v3';out.mkdir(exist_ok=True);torch.set_num_threads(3);torch.manual_seed(7301);rng=np.random.default_rng(7301)
 path=ROOT/'results/plog_candidate_training_v21';meta=json.loads((path/'manifest.json').read_text());rows=meta['candidates'];data=dict(np.load(path/'tensors.npz'));data['rejected']=np.array([r['rejected'] for r in rows],np.float32)
 safety=json.loads((out/'base_safety_labels.json').read_text());base_unsafe=np.array([r['unsafe'] for r in safety['images']],bool)
 assert len(base_unsafe)==len(rows)
 train=np.array([i for i,r in enumerate(rows) if r['split']=='train']);test=np.array([i for i,r in enumerate(rows) if r['split']=='test']);events=sorted({r['event'] for r in rows if r['split']=='validation'});cal_events=events[-2:];gate_events=events[:-2]
 gate=np.array([i for i,r in enumerate(rows) if r['event'] in gate_events and r['split']=='validation']);cal=np.array([i for i,r in enumerate(rows) if r['event'] in cal_events and r['split']=='validation'])
 def pairs_for(ids):return data['pairs'][np.isin(data['pairs'][:,0],ids)]
 tp,gp,cp,ep=[pairs_for(x) for x in (train,gate,cal,test)]
 device=torch.device('mps' if torch.backends.mps.is_available() else 'cpu');initial=torch.load(out/'before/checkpoints/plog_style_layout_net.pt',weights_only=True,map_location='cpu');model=ScrapbookAestheticLayoutNet(version=initial['feature_version'],pretrained=False).to(device);model.load_state_dict(initial['model_state_dict']);teacher=copy.deepcopy(model).eval()
 for p in teacher.parameters():p.requires_grad=False
 incumbent={k:v.detach().cpu().clone() for k,v in model.state_dict().items()};_,cert_raw=evaluate(model,data,gate,gp,rows,device);cert_epoch=0
 optimizer=torch.optim.AdamW(model.parameters(),lr=1e-4,weight_decay=1e-2);cert_optim=copy.deepcopy(optimizer.state_dict());history=[];logs=[]
 safe_pairs=np.array([not rows[w]['rejected'] and not rows[l]['rejected'] and rows[w]['maxProtectedRegionOcclusion']==0 and rows[l]['maxProtectedRegionOcclusion']==0 for w,l in tp]);hard=np.array([2<=rows[w]['objective']-rows[l]['objective']<=5 and safe_pairs[j] for j,(w,l) in enumerate(tp)]);hard_ids=np.flatnonzero(hard);safe_ids=np.flatnonzero(safe_pairs)
 sig=max(.025,float(np.std(data['objective'][train][data['rejected'][train]==0]/100)))
 print('v3: gate events',gate_events,'calibration events',cal_events,'hard pairs',len(hard_ids),flush=True)
 for epoch in range(1,31):
  weights=schedule(epoch);model.freeze_backbone(warmup=epoch<=8 or epoch>=21)
  if epoch>=21:
   for name,p in model.named_parameters():p.requires_grad=name.startswith(('decoder.','critic_head.','critic_refinement.'))
  for group in optimizer.param_groups:group['lr']=1e-4 if epoch<21 else 5e-5
  model.train();stats=[];order=np.concatenate([rng.choice(hard_ids,512),rng.choice(safe_ids,384),rng.integers(len(tp),size=384)]);rng.shuffle(order)
  for step in range(0,len(order),32):
   pair=tp[order[step:step+32]];ids=pair.T.copy().reshape(-1);b=batch(data,ids,device);pred=model(b['pixels'].float()/255);geom,attrs,types,ce,design,absolute,risk=supervised(pred,b)
   # Hard constraints are labels measured from the actual rendered corpus.
   safe=torch.tensor(~base_unsafe[ids],device=device);base_per=F.binary_cross_entropy_with_logits(pred['risk'],(~safe).float(),reduction='none')
   if epoch>=9:base_per=base_per*(~safe) # satisfied hard constraints give no further base gradient
   base=base_per.mean()+F.smooth_l1_loss(pred['critic'][~safe],b['objective'][~safe]/100,beta=.08) if (~safe).any() else base_per.mean()
   fine=geom+.15*attrs+.1*types+.1*ce+3*design+12*absolute
   # Diversity regularization acts on predictions, not on fabricated layout IDs.
   fine=fine+torch.relu(.025-pred['elementGeometry'][:,:,:4].std(0)).mean()
   win,lose=pred['critic'].chunk(2);gap=(b['objective'][:len(pair)]-b['objective'][len(pair):])/100
   q=torch.tensor([not rows[w]['rejected'] and not rows[l]['rejected'] for w,l in pair],device=device);scale=torch.where(q,4/sig,8.)
   rank=F.binary_cross_entropy_with_logits(scale*(win-lose),torch.sigmoid(scale*gap))+2*((win-lose-gap).square()*torch.where(q,1/sig**2,1.)).mean()
   ref=rank.new_zeros(())
   if step%128==0:
    ix=rng.integers(len(data['exemplars']),size=6);px=torch.tensor(data['exemplars'][ix].reshape(-1,*data['exemplars'].shape[2:]),device=device,dtype=torch.float32)/255;v=model(px)['critic'].reshape(-1,2);lw=torch.tensor(data['exemplarWeights'][ix],device=device);lw=lw/lw.mean();ref=(F.softplus(-6*(v[:,0]-v[:,1]))*lw).mean()
   pref=rank+.4*ref
   with torch.no_grad():old=teacher(b['pixels'].float()/255)['critic']
   keep=((pred['critic']-old).square()*(~safe)).mean()
   loss=float(weights[0])*base*15+float(weights[1])*fine+float(weights[2])*pref+3*keep
   if not torch.isfinite(loss):raise FloatingPointError('Non-finite real training loss')
   optimizer.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),2);optimizer.step();stats.append([float(x.detach().cpu()) for x in (loss,base,fine,pref)])
  validation,raw=evaluate(model,data,gate,gp,rows,device);h={'epoch':epoch,'weights':weights.tolist(),'baseLoss':float(np.mean(stats,0)[1]),'fineLoss':float(np.mean(stats,0)[2]),'preferenceLoss':float(np.mean(stats,0)[3]),'validation':validation['critic_head']};history.append(h)
  if epoch%2==0:
   evidence=certify(raw,cert_raw,data['objective'][gate],gate,gp,rows,seed=7301+epoch);evidence.update(epoch=epoch,incumbentEpoch=cert_epoch)
   if evidence['accepted']:
    incumbent={k:v.detach().cpu().clone() for k,v in model.state_dict().items()};cert_raw=raw.copy();cert_epoch=epoch;cert_optim=copy.deepcopy(optimizer.state_dict());torch.save({'feature_version':initial['feature_version'],'model_state_dict':incumbent,'epoch':epoch},out/'certified_best.pt')
   else:model.load_state_dict(incumbent);optimizer.load_state_dict(cert_optim)
   logs.append(evidence)
  (out/'training_progress.json').write_text(json.dumps({'curriculumSchedule':history,'certifiedGateLog':logs,'certifiedEpoch':cert_epoch,'testNotEvaluated':True},ensure_ascii=False,indent=2));print('epoch',epoch,'val',round(validation['critic_head']['pearson'],4),'safe',round(validation['critic_head']['safeCandidates']['pearson'],4),'certified',cert_epoch,flush=True)
 model.load_state_dict(incumbent);cal_result,cal_raw=evaluate(model,data,cal,cp,rows,device);affine,temp=calibrate(cal_raw,cal,cp,rows,data['objective'][cal]);calibrated_test,_=evaluate(model,data,test,ep,rows,device,affine);test_result,_=evaluate(model,data,test,ep,rows,device)
 seal=json.loads((out/'sealed_before.json').read_text());assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in seal.items())
 original=json.loads((out/'before/results/plog_training_report.json').read_text());original.update(model='ScrapbookAestheticLayoutNet v3',featureVersion=initial['feature_version'],parameterCount=sum(p.numel() for p in model.parameters()),epochsRun=30,selectedEpoch=cert_epoch,trainingSeconds=time.perf_counter()-start,critic_head=test_result['critic_head'],test=test_result,validation=cal_result,curriculumSchedule=history,certifiedGateLog=logs,T_cal=temp['T_cal'],temperatureCalibration=temp,calibration={'scale':affine[0],'offset':affine[1],'fitSplit':'calibration events only'},calibrationEvents=cal_events,certificationEvents=gate_events,history=history,sealedCoreAndYuNetUnchanged=True,certifiedGateProtocol='1000 paired event-cluster bootstraps, empirical Bonferroni-adjusted lower bounds for both safe Pearson and safe pair win rate; failed candidates and optimizer state rolled back',referenceSplitsUsed=['train'],baseSafetyMeasurements={'matteAssetCount':safety['matteAssetCount'],'unsafeCount':safety['unsafeCount'],'rules':['zero protected-region occlusion','WCAG >=4.5','actual alpha component fragmentation','Chinese kinsoku']},initialIncumbentAssumedPreviouslyApproved=True)
 original['initializeCheckpointSha256']=hashlib.sha256((out/'before/checkpoints/plog_style_layout_net.pt').read_bytes()).hexdigest()
 original['scoreCalibratedCriticHead']=calibrated_test['critic_head']
 original['rawCriticHead']=test_result['critic_head']
 original['criticMetricDefinition']='critic_head is untransformed network output; acceptance uses raw output. scoreCalibratedCriticHead is a clipped affine objective-score estimate from independent calibration events.'
 original['samplingProtocol']='Per epoch: 512 actual 2–5-point safe pairs, 384 safe pairs, 384 whole-pool pairs, sampled from training events only.'
 original['regressionProtocol']={'lossImplementation':'backend/plog_v3_training.py','temperature':'safe scale 4/training-only score sigma; other pairs scale 8','referencePairType':'Source image versus measured deterministic degradation; constructed preference, not human judgments.'}
 original['selectionProtocol']=original['certifiedGateProtocol']
 original['stagedTrainingProtocol']='30-epoch curriculum; every two epochs reject and restore incumbent plus optimizer unless both paired event-bootstrap delta lower bounds exceed zero.'
 original['modelPublication']={'newWeightsAccepted':cert_epoch>0,'incumbentRetained':cert_epoch==0,'note':'Epoch zero means previous approved numeric weights retained, with calibration fit on separate validation events.'}
 original['previousVersionBaseline']=original.pop('warmStartBaselineCurrentProtocol',None)
 original.pop('testDiagnostics',None)
 original['calibrationValidation']=original.pop('validation')
 c=test_result['critic_head'];original['acceptance']={'pearsonAtLeast075':c['pearson']>=.75,'safePearsonAtLeast055':c['safeCandidates']['pearson']>=.55,'safeSpearmanAtLeast055':c['safeCandidates']['spearman']>=.55,'pairAccuracyAtLeast082':c['pairAccuracy']>=.82};original['evaluationCorpus']['calibrationIsolation']='Two validation events for temperature/score calibration, six distinct validation events for certification, original test events untouched.'
 # Publish only the certified incumbent; epoch zero explicitly means retention.
 ckpt={'feature_version':initial['feature_version'],'model_version':'v3','model_state_dict':incumbent,'critic_calibration':affine,'preference_calibration':temp,'selected_epoch':cert_epoch,'certified':cert_epoch>0,'incumbentRetained':cert_epoch==0};tmp=ROOT/'checkpoints/plog_style_layout_net.tmp';torch.save(ckpt,tmp);tmp.replace(ROOT/'checkpoints/plog_style_layout_net.pt');torch.save(ckpt,out/'certified_best.pt');original['checkpointSha256']=hashlib.sha256((ROOT/'checkpoints/plog_style_layout_net.pt').read_bytes()).hexdigest();(ROOT/'results/plog_training_report.json').write_text(json.dumps(original,ensure_ascii=False,indent=2));print(json.dumps({'certifiedEpoch':cert_epoch,'test':c}),flush=True)
